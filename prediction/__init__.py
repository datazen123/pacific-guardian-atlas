"""
Pacific Guardian Atlas Prediction Module.

Neural Operator-based earthquake disaster cascade prediction.

Models:
- fno_model: Fourier Neural Operator for seismic grid prediction
- stgnn_model: Spatial-Temporal GNN for infrastructure cascades
- ensemble: Multi-model probabilistic ensemble
- inference: < 500ms inference engine
"""

from .fno_model import FNOModel, FNOLightweight, SpectralConv2d, FNOBlock
from .stgnn_model import (
    STGNNModel,
    STGNNLightweight,
    STGNNLayer,
    GraphAttentionLayer,
    TemporalConvBlock,
)
from .ensemble import EnsembleModel, EnsemblePrediction, UncertaintyEstimator
from .inference import (
    ModelEnsembleInference,
    InferenceConfig,
    InferenceResult,
    create_inference_engine,
    LatencyTracker,
)

__version__ = "0.1.0"

__all__ = [
    # FNO
    "FNOModel",
    "FNOLightweight",
    "SpectralConv2d",
    "FNOBlock",
    # ST-GNN
    "STGNNModel",
    "STGNNLightweight",
    "STGNNLayer",
    "GraphAttentionLayer",
    "TemporalConvBlock",
    # Ensemble
    "EnsembleModel",
    "EnsemblePrediction",
    "UncertaintyEstimator",
    # Inference
    "ModelEnsembleInference",
    "InferenceConfig",
    "InferenceResult",
    "create_inference_engine",
    "LatencyTracker",
]
