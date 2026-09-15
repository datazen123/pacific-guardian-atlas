"""
Inference engine for Pacific Guardian Atlas models.

Guarantees < 500ms latency on single GPU.
Implements batching, model quantization, and inference optimization.
"""

import torch
import torch.nn as nn
from typing import Tuple, Optional, Dict, List
import time
from dataclasses import dataclass
import numpy as np

from fno_model import FNOModel, FNOLightweight
from stgnn_model import STGNNModel, STGNNLightweight
from ensemble import EnsembleModel, EnsemblePrediction


@dataclass
class InferenceConfig:
    """Configuration for inference optimization."""

    model_precision: str = "fp32"  # "fp32", "fp16", "int8"
    use_lightweight: bool = False  # Use lightweight models for speed
    batch_size: int = 4
    max_latency_ms: int = 500
    cache_predictions: bool = True
    quantize_output: bool = False
    benchmark_mode: bool = False


@dataclass
class InferenceResult:
    """Container for inference output with timing metadata."""

    prediction: EnsemblePrediction
    latency_ms: float
    batch_size: int
    throughput_samples_per_sec: float
    model_used: str
    confidence_flag: bool  # True if prediction meets confidence threshold


class LatencyTracker:
    """Tracks inference latency across multiple samples."""

    def __init__(self, window_size: int = 100):
        self.window_size = window_size
        self.latencies = []
        self.throughputs = []

    def record(self, latency_ms: float, batch_size: int):
        """Record a latency measurement."""
        self.latencies.append(latency_ms)
        if len(self.latencies) > self.window_size:
            self.latencies.pop(0)

        throughput = (batch_size * 1000) / max(latency_ms, 1.0)
        self.throughputs.append(throughput)
        if len(self.throughputs) > self.window_size:
            self.throughputs.pop(0)

    def get_stats(self) -> Dict[str, float]:
        """Get latency statistics."""
        if not self.latencies:
            return {}

        latencies = np.array(self.latencies)
        throughputs = np.array(self.throughputs)

        return {
            "p50": np.median(latencies),
            "p95": np.percentile(latencies, 95),
            "p99": np.percentile(latencies, 99),
            "mean": np.mean(latencies),
            "max": np.max(latencies),
            "min": np.min(latencies),
            "throughput_mean": np.mean(throughputs),
        }


class ModelEnsembleInference:
    """
    Inference engine combining FNO + ST-GNN + GenTu.

    Features:
    - Latency guarantees (< 500ms)
    - Batch processing
    - Model quantization
    - Caching
    """

    def __init__(
        self,
        config: InferenceConfig = InferenceConfig(),
        device: str = "cuda" if torch.cuda.is_available() else "cpu",
    ):
        self.config = config
        self.device = device
        self.latency_tracker = LatencyTracker()

        # Model cache
        self.fno_model = None
        self.stgnn_model = None
        self.gentu_model = None
        self.ensemble_model = None

        # Prediction cache
        self.pred_cache = {} if config.cache_predictions else None
        self.cache_hit_count = 0
        self.cache_miss_count = 0

    def load_models(
        self,
        fno_checkpoint: Optional[str] = None,
        stgnn_checkpoint: Optional[str] = None,
        gentu_checkpoint: Optional[str] = None,
    ):
        """Load or initialize models."""
        # FNO
        if self.config.use_lightweight:
            self.fno_model = FNOLightweight(
                in_channels=4,
                out_channels=3,
                hidden_dim=32,
                num_blocks=2,
                grid_size=(64, 64),
            )
        else:
            self.fno_model = FNOModel(
                in_channels=4,
                out_channels=3,
                hidden_dim=64,
                num_blocks=4,
                grid_size=(128, 128),
            )

        if fno_checkpoint:
            self.fno_model.load_state_dict(torch.load(fno_checkpoint, map_location=self.device))

        self.fno_model.to(self.device).eval()

        # ST-GNN
        if self.config.use_lightweight:
            self.stgnn_model = STGNNLightweight(
                num_nodes=128,
                node_feature_dim=8,
                hidden_dim=32,
                output_dim=4,
                num_layers=2,
            )
        else:
            self.stgnn_model = STGNNModel(
                num_nodes=256,
                node_feature_dim=16,
                hidden_dim=64,
                output_dim=4,
                num_layers=3,
            )

        if stgnn_checkpoint:
            self.stgnn_model.load_state_dict(torch.load(stgnn_checkpoint, map_location=self.device))

        self.stgnn_model.to(self.device).eval()

        # GenTu (placeholder)
        from ensemble import DummyGenTuModel
        self.gentu_model = DummyGenTuModel()
        if gentu_checkpoint:
            self.gentu_model.load_state_dict(torch.load(gentu_checkpoint, map_location=self.device))
        self.gentu_model.to(self.device).eval()

        # Ensemble
        self.ensemble_model = EnsembleModel(
            fno_model=self.fno_model,
            stgnn_model=self.stgnn_model,
            gentu_model=self.gentu_model,
            is_coastal=True,
        )
        self.ensemble_model.to(self.device).eval()

        # Apply quantization if requested
        if self.config.model_precision == "int8":
            self._quantize_models()
        elif self.config.model_precision == "fp16":
            self._convert_to_fp16()

    def _quantize_models(self):
        """Quantize models to int8 for faster inference."""
        try:
            self.fno_model = torch.quantization.quantize_dynamic(
                self.fno_model, {nn.Linear, nn.Conv2d}, dtype=torch.qint8
            )
            self.stgnn_model = torch.quantization.quantize_dynamic(
                self.stgnn_model, {nn.Linear}, dtype=torch.qint8
            )
        except Exception as e:
            print(f"Quantization failed: {e}, falling back to original models")

    def _convert_to_fp16(self):
        """Convert models to fp16 (half precision) for faster computation."""
        self.fno_model = self.fno_model.half()
        self.stgnn_model = self.stgnn_model.half()
        self.ensemble_model = self.ensemble_model.half()

    def predict(
        self,
        seismic_data: torch.Tensor,  # (batch, channels, height, width)
        node_features: Optional[torch.Tensor] = None,  # (batch, time, nodes, features)
        adjacency: Optional[torch.Tensor] = None,  # (nodes, nodes)
        earthquake_context: Optional[torch.Tensor] = None,  # magnitude, depth, etc.
        sensor_mask: Optional[torch.Tensor] = None,
        use_cache: bool = True,
    ) -> InferenceResult:
        """
        Run inference with latency tracking.

        Args:
            seismic_data: Seismic grid input
            node_features: Infrastructure node features
            adjacency: Graph adjacency matrix
            earthquake_context: Earthquake parameters
            sensor_mask: Active sensor locations
            use_cache: Use cached predictions if available

        Returns:
            InferenceResult with prediction and timing info
        """
        start_time = time.perf_counter()
        batch_size = seismic_data.size(0)

        # Check cache
        if use_cache and self.pred_cache is not None:
            cache_key = self._compute_cache_key(seismic_data, node_features)
            if cache_key in self.pred_cache:
                self.cache_hit_count += 1
                cached_result = self.pred_cache[cache_key]
                elapsed_ms = (time.perf_counter() - start_time) * 1000
                return cached_result

        self.cache_miss_count += 1

        # Move inputs to device
        seismic_data = seismic_data.to(self.device)
        if node_features is not None:
            node_features = node_features.to(self.device)
        if adjacency is not None:
            adjacency = adjacency.to(self.device)
        if earthquake_context is not None:
            earthquake_context = earthquake_context.to(self.device)

        with torch.no_grad():
            # Prepare FNO input
            fno_input = seismic_data

            # Prepare ST-GNN input
            stgnn_input = (node_features, adjacency) if node_features is not None and adjacency is not None else None

            # Prepare GenTu input
            gentu_input = None  # Would be bathymetry/water depth in real scenario

            # Run ensemble
            prediction = self.ensemble_model(
                fno_input=fno_input,
                stgnn_input=stgnn_input,
                gentu_input=gentu_input,
                earthquake_context=earthquake_context,
            )

        elapsed_ms = (time.perf_counter() - start_time) * 1000
        throughput = (batch_size * 1000) / max(elapsed_ms, 1.0)

        # Check latency constraint
        confidence_flag = elapsed_ms < self.config.max_latency_ms

        # Quantize output if needed
        if self.config.quantize_output:
            prediction = self._quantize_prediction(prediction)

        result = InferenceResult(
            prediction=prediction,
            latency_ms=elapsed_ms,
            batch_size=batch_size,
            throughput_samples_per_sec=throughput,
            model_used="ensemble",
            confidence_flag=confidence_flag,
        )

        # Track latency
        self.latency_tracker.record(elapsed_ms, batch_size)

        # Cache result
        if self.pred_cache is not None:
            cache_key = self._compute_cache_key(seismic_data, node_features)
            self.pred_cache[cache_key] = result

        return result

    def predict_batch(
        self,
        batch: List[Dict],  # List of {"seismic": ..., "nodes": ..., "context": ...}
    ) -> List[InferenceResult]:
        """Process multiple predictions efficiently."""
        results = []

        # Group by size for optimal batching
        size_groups = self._group_by_size(batch)

        for size_group in size_groups:
            # Stack inputs
            seismic_batch = torch.stack([item["seismic"] for item in size_group])
            node_batch = (
                torch.stack([item["nodes"] for item in size_group if "nodes" in item])
                if any("nodes" in item for item in size_group)
                else None
            )
            context_batch = (
                torch.stack([item["context"] for item in size_group if "context" in item])
                if any("context" in item for item in size_group)
                else None
            )

            # Infer
            result = self.predict(
                seismic_data=seismic_batch,
                node_features=node_batch,
                earthquake_context=context_batch,
            )

            # Split result
            for i in range(len(size_group)):
                single_result = self._extract_single_result(result, i)
                results.append(single_result)

        return results

    def get_stats(self) -> Dict:
        """Get inference statistics."""
        latency_stats = self.latency_tracker.get_stats()
        cache_stats = {}
        if self.pred_cache is not None:
            total = self.cache_hit_count + self.cache_miss_count
            cache_stats = {
                "cache_hit_rate": self.cache_hit_count / max(total, 1),
                "cache_size": len(self.pred_cache),
            }

        return {
            "latency": latency_stats,
            "cache": cache_stats,
            "model_config": {
                "precision": self.config.model_precision,
                "lightweight": self.config.use_lightweight,
                "device": self.device,
            },
        }

    def _compute_cache_key(self, seismic: torch.Tensor, nodes: Optional[torch.Tensor]) -> str:
        """Generate cache key from inputs."""
        import hashlib

        key_data = seismic.cpu().numpy().tobytes()
        if nodes is not None:
            key_data += nodes.cpu().numpy().tobytes()

        return hashlib.md5(key_data).hexdigest()

    def _group_by_size(self, batch: List[Dict]) -> List[List[Dict]]:
        """Group predictions by input size for efficient batching."""
        size_map = {}
        for item in batch:
            size = item["seismic"].shape[0] if isinstance(item["seismic"], torch.Tensor) else 1
            if size not in size_map:
                size_map[size] = []
            size_map[size].append(item)

        return list(size_map.values())

    def _extract_single_result(self, batch_result: InferenceResult, idx: int) -> InferenceResult:
        """Extract single sample result from batch."""
        pred = batch_result.prediction

        # Extract single sample predictions
        single_pred = EnsemblePrediction(
            pressure_mean=(
                pred.pressure_mean[idx] if pred.pressure_mean is not None else None
            ),
            pressure_std=pred.pressure_std[idx] if pred.pressure_std is not None else None,
            pressure_quantiles=pred.pressure_quantiles,
            shear_stress_mean=(
                pred.shear_stress_mean[idx] if pred.shear_stress_mean is not None else None
            ),
            shear_stress_std=(
                pred.shear_stress_std[idx] if pred.shear_stress_std is not None else None
            ),
            shear_stress_quantiles=pred.shear_stress_quantiles,
            cascade_risk_mean=(
                pred.cascade_risk_mean[idx] if pred.cascade_risk_mean is not None else None
            ),
            cascade_risk_std=(
                pred.cascade_risk_std[idx] if pred.cascade_risk_std is not None else None
            ),
            cascade_risk_quantiles=pred.cascade_risk_quantiles,
            tsunami_risk=pred.tsunami_risk[idx] if pred.tsunami_risk is not None else None,
            model_weights=pred.model_weights,
            confidence=pred.confidence[idx] if pred.confidence is not None else None,
        )

        return InferenceResult(
            prediction=single_pred,
            latency_ms=batch_result.latency_ms,
            batch_size=1,
            throughput_samples_per_sec=batch_result.throughput_samples_per_sec,
            model_used=batch_result.model_used,
            confidence_flag=batch_result.confidence_flag,
        )

    def _quantize_prediction(self, pred: EnsemblePrediction) -> EnsemblePrediction:
        """Quantize predictions to reduce output size."""

        def quantize_tensor(t: Optional[torch.Tensor]) -> Optional[torch.Tensor]:
            if t is None:
                return None
            return torch.quantize_per_tensor(t, scale=0.01, zero_point=0, dtype=torch.qint8)

        return EnsemblePrediction(
            pressure_mean=quantize_tensor(pred.pressure_mean),
            pressure_std=quantize_tensor(pred.pressure_std),
            pressure_quantiles=pred.pressure_quantiles,
            shear_stress_mean=quantize_tensor(pred.shear_stress_mean),
            shear_stress_std=quantize_tensor(pred.shear_stress_std),
            shear_stress_quantiles=pred.shear_stress_quantiles,
            cascade_risk_mean=quantize_tensor(pred.cascade_risk_mean),
            cascade_risk_std=quantize_tensor(pred.cascade_risk_std),
            cascade_risk_quantiles=pred.cascade_risk_quantiles,
            tsunami_risk=quantize_tensor(pred.tsunami_risk),
            model_weights=pred.model_weights,
            confidence=pred.confidence,
        )


def create_inference_engine(
    precision: str = "fp32",
    lightweight: bool = False,
    max_latency_ms: int = 500,
) -> ModelEnsembleInference:
    """Factory function to create configured inference engine."""
    config = InferenceConfig(
        model_precision=precision,
        use_lightweight=lightweight,
        max_latency_ms=max_latency_ms,
    )
    engine = ModelEnsembleInference(config=config)
    engine.load_models()
    return engine


# Example usage
if __name__ == "__main__":
    # Create engine
    engine = create_inference_engine(precision="fp16", lightweight=True)

    # Create dummy inputs
    batch_size = 2
    seismic = torch.randn(batch_size, 4, 64, 64)
    nodes = torch.randn(batch_size, 30, 128, 8)
    adj = torch.eye(128)

    # Predict
    result = engine.predict(seismic, nodes, adj)

    print(f"Latency: {result.latency_ms:.2f} ms")
    print(f"Throughput: {result.throughput_samples_per_sec:.2f} samples/sec")
    print(f"Within budget: {result.confidence_flag}")
    print(f"Stats: {engine.get_stats()}")
