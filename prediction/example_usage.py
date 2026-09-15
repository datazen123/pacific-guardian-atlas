"""
Example usage of Pacific Guardian Atlas prediction models.

Demonstrates:
1. Loading models
2. Preparing seismic + infrastructure data
3. Running ensemble inference
4. Interpreting probabilistic outputs
"""

import torch
import torch.nn as nn
from typing import Tuple, Dict
import numpy as np

from fno_model import FNOModel, FNOLightweight
from stgnn_model import STGNNModel, STGNNLightweight
from ensemble import EnsembleModel, DummyGenTuModel
from inference import create_inference_engine, InferenceConfig


def create_synthetic_seismic_data(
    batch_size: int = 2,
    height: int = 128,
    width: int = 128,
    grid_spacing_m: float = 1000.0,
) -> Tuple[torch.Tensor, torch.Tensor]:
    """
    Create synthetic seismic data (P-wave velocity + sensor grid).

    Args:
        batch_size: Number of samples
        height, width: Grid dimensions
        grid_spacing_m: Physical spacing between grid points

    Returns:
        (seismic_tensor, grid_metadata)
    """
    # 3-component P-wave velocity (Vx, Vy, Vz) + 1 sensor activation channel
    # Typical range: 100-1000 m/s for seismic waves
    vx = torch.randn(batch_size, 1, height, width) * 100  # m/s
    vy = torch.randn(batch_size, 1, height, width) * 100
    vz = torch.randn(batch_size, 1, height, width) * 100

    # Sensor grid: which sensors are active (0/1)
    sensor_grid = torch.randint(0, 2, (batch_size, 1, height, width)).float()

    # Combine
    seismic_data = torch.cat([vx, vy, vz, sensor_grid], dim=1)

    # Metadata
    metadata = {
        "grid_shape": (height, width),
        "spacing_m": grid_spacing_m,
        "coverage_pct": sensor_grid.mean().item() * 100,
    }

    return seismic_data, metadata


def create_synthetic_infrastructure_graph(
    batch_size: int = 2,
    num_nodes: int = 256,
    time_steps: int = 30,
    num_node_features: int = 16,
) -> Tuple[torch.Tensor, torch.Tensor, Dict]:
    """
    Create synthetic infrastructure graph.

    Nodes: Buildings (50), water mains (100), power substations (50), misc (56)
    Edges: Simulated dependencies between infrastructure

    Args:
        batch_size: Number of samples
        num_nodes: Total nodes in graph
        time_steps: Temporal window (minutes)
        num_node_features: Features per node (acceleration, pressure, voltage, etc.)

    Returns:
        (node_features, adjacency_matrix, node_info)
    """
    # Node features over time
    # Features: [acceleration_x, acceleration_y, acceleration_z, pressure, voltage, water_flow, ...]
    node_features = torch.randn(batch_size, time_steps, num_nodes, num_node_features)

    # Adjacency matrix: sparse graph of infrastructure dependencies
    # Scale: can be weighted by connection type/distance
    adjacency = torch.zeros(num_nodes, num_nodes)

    # Buildings → nearby water mains
    for i in range(50):
        # Connect to 2-3 nearest water mains
        water_main_idx = 50 + (i % 30)
        adjacency[i, water_main_idx] = 1.0
        adjacency[water_main_idx, i] = 1.0

    # Water mains → power substations
    for i in range(50, 150):
        substation_idx = 150 + (i % 10)
        adjacency[i, substation_idx] = 1.0
        adjacency[substation_idx, i] = 1.0

    # Self-loops (nodes to themselves)
    adjacency += torch.eye(num_nodes)

    # Node information
    node_info = {
        "buildings": list(range(50)),
        "water_mains": list(range(50, 150)),
        "substations": list(range(150, 200)),
        "misc": list(range(200, 256)),
        "total_nodes": num_nodes,
        "sparsity": adjacency.sum().item() / (num_nodes ** 2),
    }

    return node_features, adjacency, node_info


def create_earthquake_context(
    batch_size: int = 2,
) -> torch.Tensor:
    """
    Create earthquake context features.

    Features: magnitude, depth, epicenter distance, rupture direction, etc.
    """
    # [magnitude, depth_km, distance_km, lat_offset, lon_offset, azimuth, ...]
    context = torch.zeros(batch_size, 10)

    # Magnitude: typically 4-9
    context[:, 0] = torch.rand(batch_size) * 5 + 4

    # Depth: typically 0-30 km
    context[:, 1] = torch.rand(batch_size) * 30

    # Distance: 0-100 km (coastal area)
    context[:, 2] = torch.rand(batch_size) * 100

    # Other features
    context[:, 3:] = torch.randn(batch_size, 7) * 10

    return context


def example_fno_inference():
    """Example: FNO model inference on seismic grid."""
    print("\n" + "=" * 60)
    print("FNO Model Inference Example")
    print("=" * 60)

    device = "cuda" if torch.cuda.is_available() else "cpu"

    # Create model
    model = FNOLightweight(
        in_channels=4,
        out_channels=3,
        hidden_dim=32,
        num_blocks=2,
        grid_size=(64, 64),
    )
    model.to(device).eval()

    # Create synthetic seismic data
    seismic_data, metadata = create_synthetic_seismic_data(
        batch_size=2, height=64, width=64
    )
    seismic_data = seismic_data.to(device)

    # Inference
    with torch.no_grad():
        pressure, shear_stress, cascade_risk = model(seismic_data)

    print(f"Input shape: {seismic_data.shape}")
    print(f"Pressure output shape: {pressure.shape}")
    print(f"  Mean: {pressure.mean().item():.4f}, Std: {pressure.std().item():.4f}")
    print(f"Shear stress output shape: {shear_stress.shape}")
    print(f"  Mean: {shear_stress.mean().item():.4f}, Std: {shear_stress.std().item():.4f}")
    print(f"Cascade risk output shape: {cascade_risk.shape}")
    print(f"  Mean: {cascade_risk.mean().item():.4f}, Std: {cascade_risk.std().item():.4f}")
    print(f"Grid metadata: {metadata}")
    print(f"Device: {device}")


def example_stgnn_inference():
    """Example: ST-GNN model inference on infrastructure graph."""
    print("\n" + "=" * 60)
    print("ST-GNN Model Inference Example")
    print("=" * 60)

    device = "cuda" if torch.cuda.is_available() else "cpu"

    # Create model
    model = STGNNLightweight(
        num_nodes=128,
        node_feature_dim=8,
        hidden_dim=32,
        output_dim=4,
        num_layers=2,
        prediction_horizon=30,
    )
    model.to(device).eval()

    # Create synthetic infrastructure data
    node_features, adjacency, node_info = create_synthetic_infrastructure_graph(
        batch_size=2, num_nodes=128, time_steps=30, num_node_features=8
    )
    node_features = node_features.to(device)
    adjacency = adjacency.to(device)

    # Inference
    with torch.no_grad():
        predictions, risk_scores = model(node_features, adjacency)

    print(f"Node features shape: {node_features.shape}")
    print(f"Adjacency shape: {adjacency.shape}")
    print(f"Predictions shape: {predictions.shape}")
    print(f"  (batch, time_horizon, nodes, outputs)")
    print(f"Risk scores shape: {risk_scores.shape}")
    print(f"  Outputs: [pressure, shear_stress, water_damage, power_failure]")
    print(f"Risk scores mean: {risk_scores.mean(dim=1).mean(dim=0)}")
    print(f"Node info: {node_info}")


def example_ensemble_inference():
    """Example: Full ensemble inference with probabilistic outputs."""
    print("\n" + "=" * 60)
    print("Ensemble Model Inference Example")
    print("=" * 60)

    device = "cuda" if torch.cuda.is_available() else "cpu"

    # Create models
    fno = FNOLightweight()
    fno.to(device).eval()

    stgnn = STGNNLightweight()
    stgnn.to(device).eval()

    gentu = DummyGenTuModel()
    gentu.to(device).eval()

    ensemble = EnsembleModel(
        fno_model=fno,
        stgnn_model=stgnn,
        gentu_model=gentu,
        is_coastal=True,
    )
    ensemble.to(device).eval()

    # Create inputs
    seismic_data, _ = create_synthetic_seismic_data(batch_size=2, height=64, width=64)
    seismic_data = seismic_data.to(device)

    node_features, adjacency, _ = create_synthetic_infrastructure_graph(
        batch_size=2, num_nodes=128, time_steps=30, num_node_features=8
    )
    node_features = node_features.to(device)
    adjacency = adjacency.to(device)

    context = create_earthquake_context(batch_size=2)
    context = context.to(device)

    # Inference
    with torch.no_grad():
        result = ensemble(
            fno_input=seismic_data,
            stgnn_input=(node_features, adjacency),
            earthquake_context=context,
        )

    print(f"Pressure prediction:")
    print(f"  Mean shape: {result.pressure_mean.shape}")
    print(f"  Mean value: {result.pressure_mean.mean().item():.4f}")
    print(f"  Std: {result.pressure_std.mean().item():.4f}")
    print(f"  5% quantile: {result.pressure_quantiles[0.05].mean().item():.4f}")
    print(f"  95% quantile: {result.pressure_quantiles[0.95].mean().item():.4f}")

    print(f"\nShear stress prediction:")
    print(f"  Mean value: {result.shear_stress_mean.mean().item():.4f}")
    print(f"  Std: {result.shear_stress_std.mean().item():.4f}")

    print(f"\nCascade risk prediction:")
    print(f"  Mean value: {result.cascade_risk_mean.mean().item():.4f}")
    print(f"  Range: [0, 1] (probability)")

    if result.model_weights:
        print(f"\nModel weights:")
        for model_name, weight in result.model_weights.items():
            print(f"  {model_name}: {weight:.3f}")

    if result.tsunami_risk is not None:
        print(f"\nTsunami risk:")
        print(f"  Mean: {result.tsunami_risk.mean().item():.4f}")


def example_inference_engine():
    """Example: Real-time inference engine with latency tracking."""
    print("\n" + "=" * 60)
    print("Inference Engine Example (< 500ms latency)")
    print("=" * 60)

    # Create inference engine with FP16 quantization for speed
    engine = create_inference_engine(
        precision="fp16",
        lightweight=True,
        max_latency_ms=500,
    )

    # Single prediction
    print("\nSingle prediction:")
    seismic_data, _ = create_synthetic_seismic_data(batch_size=1, height=64, width=64)
    node_features, adjacency, _ = create_synthetic_infrastructure_graph(
        batch_size=1, num_nodes=128, time_steps=30, num_node_features=8
    )

    result = engine.predict(
        seismic_data=seismic_data,
        node_features=node_features,
        adjacency=adjacency,
    )

    print(f"Latency: {result.latency_ms:.2f} ms")
    print(f"Within 500ms budget: {result.confidence_flag}")
    print(f"Throughput: {result.throughput_samples_per_sec:.2f} samples/sec")

    # Batch prediction
    print("\nBatch prediction (5 samples):")
    batch_data = [
        {
            "seismic": create_synthetic_seismic_data(batch_size=1, height=64, width=64)[0].squeeze(0),
            "nodes": create_synthetic_infrastructure_graph(
                batch_size=1, num_nodes=128, time_steps=30, num_node_features=8
            )[0].squeeze(0),
            "context": create_earthquake_context(batch_size=1),
        }
        for _ in range(5)
    ]

    results = engine.predict_batch(batch_data)
    latencies = [r.latency_ms for r in results]

    print(f"Total batch latency: {sum(latencies):.2f} ms")
    print(f"Average per sample: {np.mean(latencies):.2f} ms")
    print(f"Max latency: {max(latencies):.2f} ms")

    # Statistics
    stats = engine.get_stats()
    print(f"\nInference statistics:")
    print(f"  Latency p95: {stats['latency']['p95']:.2f} ms")
    print(f"  Latency p99: {stats['latency']['p99']:.2f} ms")
    print(f"  Throughput: {stats['latency']['throughput_mean']:.2f} samples/sec")
    if "cache" in stats:
        print(f"  Cache hit rate: {stats['cache'].get('cache_hit_rate', 0):.1%}")


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("Pacific Guardian Atlas - Example Usage")
    print("=" * 60)

    # Run examples
    example_fno_inference()
    example_stgnn_inference()
    example_ensemble_inference()
    example_inference_engine()

    print("\n" + "=" * 60)
    print("All examples completed successfully!")
    print("=" * 60 + "\n")
