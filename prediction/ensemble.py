"""
Multi-model ensemble combining FNO + ST-GNN + GenTu (tsunami).

Produces probabilistic predictions with confidence intervals.
Weighted ensemble based on model uncertainty and historical accuracy.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
from typing import Tuple, Optional, Dict, List
import numpy as np
from dataclasses import dataclass


@dataclass
class EnsemblePrediction:
    """Container for ensemble predictions with uncertainty estimates."""

    # Predictions
    pressure_mean: torch.Tensor  # (batch, height, width) or (batch, time, nodes)
    pressure_std: torch.Tensor
    pressure_quantiles: Dict[float, torch.Tensor]  # 0.05, 0.5, 0.95

    shear_stress_mean: torch.Tensor
    shear_stress_std: torch.Tensor
    shear_stress_quantiles: Dict[float, torch.Tensor]

    cascade_risk_mean: torch.Tensor
    cascade_risk_std: torch.Tensor
    cascade_risk_quantiles: Dict[float, torch.Tensor]

    tsunami_risk: Optional[torch.Tensor] = None  # If GenTu active
    model_weights: Optional[Dict[str, float]] = None  # Ensemble weights
    confidence: Optional[torch.Tensor] = None  # Overall confidence [0, 1]


class UncertaintyEstimator(nn.Module):
    """
    Estimates prediction uncertainty via learned scaling and epistemic/aleatoric components.
    """

    def __init__(self, input_dim: int, hidden_dim: int = 64):
        super(UncertaintyEstimator, self).__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 3),  # [epistemic_scale, aleatoric_scale, confidence]
        )

    def forward(self, features: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """
        Args:
            features: Input features for uncertainty estimation

        Returns:
            (epistemic_uncertainty, aleatoric_uncertainty, confidence)
        """
        out = self.net(features)
        epistemic = F.softplus(out[..., 0]) + 0.01  # Ensure > 0
        aleatoric = F.softplus(out[..., 1]) + 0.01
        confidence = torch.sigmoid(out[..., 2])
        return epistemic, aleatoric, confidence


class ModelWeightingNetwork(nn.Module):
    """
    Learns optimal weights for ensemble members based on input context.
    """

    def __init__(self, input_dim: int, num_models: int = 3, hidden_dim: int = 64):
        super(ModelWeightingNetwork, self).__init__()
        self.num_models = num_models
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, num_models),
        )

    def forward(self, context: torch.Tensor) -> torch.Tensor:
        """
        Args:
            context: Input features to determine weights

        Returns:
            Normalized weights (batch, num_models) summing to 1
        """
        logits = self.net(context)
        weights = F.softmax(logits, dim=-1)
        return weights


class EnsembleModel(nn.Module):
    """
    Probabilistic ensemble combining FNO + ST-GNN + GenTu.

    FNO: Seismic grid predictions (pressure, shear stress, cascade risk)
    ST-GNN: Infrastructure-level predictions with cascades
    GenTu: Tsunami risk (if coastal region)
    """

    def __init__(
        self,
        fno_model: Optional[nn.Module] = None,
        stgnn_model: Optional[nn.Module] = None,
        gentu_model: Optional[nn.Module] = None,
        num_samples: int = 100,  # MC samples for uncertainty
        enable_weighting: bool = True,
        is_coastal: bool = True,
    ):
        super(EnsembleModel, self).__init__()
        self.fno = fno_model
        self.stgnn = stgnn_model
        self.gentu = gentu_model
        self.num_samples = num_samples
        self.enable_weighting = enable_weighting
        self.is_coastal = is_coastal

        # Uncertainty estimators for each model
        if self.fno is not None:
            self.uncertainty_fno = UncertaintyEstimator(input_dim=3, hidden_dim=32)

        if self.stgnn is not None:
            self.uncertainty_stgnn = UncertaintyEstimator(input_dim=4, hidden_dim=32)

        if self.gentu is not None:
            self.uncertainty_gentu = UncertaintyEstimator(input_dim=1, hidden_dim=16)

        # Adaptive weighting
        if self.enable_weighting:
            num_active = sum([self.fno is not None, self.stgnn is not None, self.gentu is not None])
            self.weighting_net = ModelWeightingNetwork(
                input_dim=10,  # magnitude, depth, distance, etc.
                num_models=num_active,
            )

        # Calibration parameters (learned during training)
        self.register_parameter("pressure_bias", nn.Parameter(torch.zeros(1)))
        self.register_parameter("stress_bias", nn.Parameter(torch.zeros(1)))
        self.register_parameter("cascade_bias", nn.Parameter(torch.zeros(1)))

    def forward(
        self,
        fno_input: Optional[torch.Tensor] = None,
        stgnn_input: Optional[Tuple[torch.Tensor, torch.Tensor]] = None,
        gentu_input: Optional[torch.Tensor] = None,
        earthquake_context: Optional[torch.Tensor] = None,  # mag, depth, distance, etc.
    ) -> EnsemblePrediction:
        """
        Args:
            fno_input: Seismic grid data (batch, channels, height, width)
            stgnn_input: (node_features, adjacency) tuple
            gentu_input: Water depth/bathymetry (for tsunami)
            earthquake_context: Magnitude, depth, epicenter distance, etc.

        Returns:
            EnsemblePrediction with mean, std, quantiles for each output
        """
        predictions = {
            "pressure": [],
            "shear_stress": [],
            "cascade_risk": [],
            "tsunami_risk": [],
        }
        uncertainties = {
            "pressure": [],
            "shear_stress": [],
            "cascade_risk": [],
            "tsunami_risk": [],
        }
        model_outputs = {}

        # --- FNO Predictions ---
        if self.fno is not None and fno_input is not None:
            with torch.enable_grad() if self.training else torch.no_grad():
                fno_pred = self.fno(fno_input)
                pressure_fno, shear_fno, cascade_fno = fno_pred

                # Compute FNO features for uncertainty
                fno_features = torch.stack([pressure_fno, shear_fno, cascade_fno], dim=-1)
                fno_features = fno_features.mean(dim=(1, 2))  # Spatial average

                epistemic_fno, aleatoric_fno, conf_fno = self.uncertainty_fno(fno_features)

                predictions["pressure"].append(pressure_fno)
                predictions["shear_stress"].append(shear_fno)
                predictions["cascade_risk"].append(cascade_fno)

                uncertainties["pressure"].append((epistemic_fno, aleatoric_fno))
                uncertainties["shear_stress"].append((epistemic_fno, aleatoric_fno))
                uncertainties["cascade_risk"].append((epistemic_fno, aleatoric_fno))

                model_outputs["fno"] = {
                    "pressure": pressure_fno,
                    "shear_stress": shear_fno,
                    "cascade_risk": cascade_fno,
                    "confidence": conf_fno,
                }

        # --- ST-GNN Predictions ---
        if self.stgnn is not None and stgnn_input is not None:
            x_nodes, adj = stgnn_input
            with torch.enable_grad() if self.training else torch.no_grad():
                stgnn_preds, risk_scores = self.stgnn(x_nodes, adj)

                # stgnn_preds: (batch, time, nodes, output_dim)
                # risk_scores: (batch, nodes, output_dim)
                # output_dim = [pressure, shear_stress, water_damage, power_failure]

                pressure_stgnn = risk_scores[..., 0]
                shear_stgnn = risk_scores[..., 1]
                cascade_stgnn = (risk_scores[..., 2] + risk_scores[..., 3]) / 2  # Avg water + power

                stgnn_features = risk_scores.mean(dim=1)  # Average across nodes
                epistemic_stgnn, aleatoric_stgnn, conf_stgnn = self.uncertainty_stgnn(stgnn_features)

                predictions["pressure"].append(pressure_stgnn)
                predictions["shear_stress"].append(shear_stgnn)
                predictions["cascade_risk"].append(cascade_stgnn)

                uncertainties["pressure"].append((epistemic_stgnn, aleatoric_stgnn))
                uncertainties["shear_stress"].append((epistemic_stgnn, aleatoric_stgnn))
                uncertainties["cascade_risk"].append((epistemic_stgnn, aleatoric_stgnn))

                model_outputs["stgnn"] = {
                    "pressure": pressure_stgnn,
                    "shear_stress": shear_stgnn,
                    "cascade_risk": cascade_stgnn,
                    "confidence": conf_stgnn,
                }

        # --- GenTu Tsunami Predictions (coastal only) ---
        tsunami_risk = None
        if self.gentu is not None and self.is_coastal and gentu_input is not None:
            with torch.enable_grad() if self.training else torch.no_grad():
                tsunami_risk = self.gentu(gentu_input)
                gentu_features = tsunami_risk.mean(dim=(1, 2), keepdim=True)
                epistemic_gentu, aleatoric_gentu, conf_gentu = self.uncertainty_gentu(gentu_features)

                predictions["tsunami_risk"].append(tsunami_risk)
                uncertainties["tsunami_risk"].append((epistemic_gentu, aleatoric_gentu))

                model_outputs["gentu"] = {
                    "tsunami_risk": tsunami_risk,
                    "confidence": conf_gentu,
                }

        # --- Ensemble Weighting ---
        model_weights = self._compute_model_weights(earthquake_context, model_outputs)

        # --- Combine Predictions ---
        ensemble_pred = self._weighted_ensemble(
            predictions, uncertainties, model_weights
        )
        ensemble_pred.model_weights = model_weights
        ensemble_pred.tsunami_risk = tsunami_risk

        return ensemble_pred

    def _compute_model_weights(
        self,
        earthquake_context: Optional[torch.Tensor],
        model_outputs: Dict,
    ) -> Dict[str, float]:
        """Compute adaptive weights based on earthquake context and model confidence."""
        if not self.enable_weighting or earthquake_context is None:
            # Equal weights
            return {"fno": 0.4, "stgnn": 0.4, "gentu": 0.2} if self.is_coastal else {"fno": 0.5, "stgnn": 0.5}

        batch_size = earthquake_context.size(0)
        weights_logits = self.weighting_net(earthquake_context)  # (batch, num_models)
        weights = torch.softmax(weights_logits, dim=-1)

        # Average across batch
        weights_avg = weights.mean(dim=0).detach().cpu().numpy()

        models = list(model_outputs.keys())
        return {model: float(w) for model, w in zip(models, weights_avg)}

    def _weighted_ensemble(
        self,
        predictions: Dict[str, List[torch.Tensor]],
        uncertainties: Dict[str, List[Tuple[torch.Tensor, torch.Tensor]]],
        weights: Dict[str, float],
    ) -> EnsemblePrediction:
        """Combine predictions using weighted averaging and uncertainty propagation."""

        def ensemble_quantity(preds_list, unc_list, quantity_weights):
            """Weighted mean and variance combination."""
            if not preds_list:
                return None, None, {}

            # Normalize weights
            total_weight = sum(quantity_weights.values())
            norm_weights = {k: v / total_weight for k, v in quantity_weights.items()}

            # Weighted mean
            weighted_sum = sum(
                p * w for p, w in zip(preds_list, norm_weights.values())
            )

            # Variance: E[Var] + Var[E]
            epistemic_total = torch.zeros_like(weighted_sum)
            aleatoric_total = torch.zeros_like(weighted_sum)

            for (epi, alea), w in zip(unc_list, norm_weights.values()):
                epistemic_total = epistemic_total + (epi ** 2) * (w ** 2)
                aleatoric_total = aleatoric_total + alea * w

            std = torch.sqrt(epistemic_total + aleatoric_total)

            # Quantiles via percentile approximation
            quantiles = {
                0.05: weighted_sum - 1.96 * std,
                0.50: weighted_sum,
                0.95: weighted_sum + 1.96 * std,
            }

            return weighted_sum, std, quantiles

        # Pressure
        pressure_mean, pressure_std, pressure_q = ensemble_quantity(
            predictions["pressure"],
            uncertainties["pressure"],
            weights,
        )

        # Shear stress
        stress_mean, stress_std, stress_q = ensemble_quantity(
            predictions["shear_stress"],
            uncertainties["shear_stress"],
            weights,
        )

        # Cascade risk
        cascade_mean, cascade_std, cascade_q = ensemble_quantity(
            predictions["cascade_risk"],
            uncertainties["cascade_risk"],
            weights,
        )

        # Tsunami risk (if available)
        tsunami_mean, tsunami_std, tsunami_q = ensemble_quantity(
            predictions["tsunami_risk"],
            uncertainties["tsunami_risk"],
            weights if "gentu" in weights else {},
        )

        # Overall confidence
        all_confidences = []
        for model_name, model_data in self._get_model_confidences().items():
            if model_name in weights:
                all_confidences.append(model_data * weights[model_name])
        confidence = sum(all_confidences) if all_confidences else None

        return EnsemblePrediction(
            pressure_mean=pressure_mean + self.pressure_bias if pressure_mean is not None else None,
            pressure_std=pressure_std,
            pressure_quantiles=pressure_q if pressure_q else {},
            shear_stress_mean=stress_mean + self.stress_bias if stress_mean is not None else None,
            shear_stress_std=stress_std,
            shear_stress_quantiles=stress_q if stress_q else {},
            cascade_risk_mean=cascade_mean + self.cascade_bias if cascade_mean is not None else None,
            cascade_risk_std=cascade_std,
            cascade_risk_quantiles=cascade_q if cascade_q else {},
            tsunami_risk=tsunami_mean if tsunami_mean is not None else None,
            confidence=confidence,
        )

    def _get_model_confidences(self) -> Dict[str, float]:
        """Get calibrated confidence scores per model."""
        # Placeholder: in practice, these are learned from validation data
        return {
            "fno": 0.85,
            "stgnn": 0.80,
            "gentu": 0.75,
        }

    def calibrate(
        self,
        predictions: EnsemblePrediction,
        ground_truth: Dict[str, torch.Tensor],
    ) -> float:
        """
        Calibrate ensemble biases using ground truth.

        Returns MSE calibration loss.
        """
        loss = 0.0

        if "pressure" in ground_truth and predictions.pressure_mean is not None:
            loss += F.mse_loss(predictions.pressure_mean, ground_truth["pressure"])

        if "shear_stress" in ground_truth and predictions.shear_stress_mean is not None:
            loss += F.mse_loss(predictions.shear_stress_mean, ground_truth["shear_stress"])

        if "cascade_risk" in ground_truth and predictions.cascade_risk_mean is not None:
            loss += F.mse_loss(predictions.cascade_risk_mean, ground_truth["cascade_risk"])

        return loss.item() if isinstance(loss, torch.Tensor) else loss


class DummyGenTuModel(nn.Module):
    """Placeholder GenTu (tsunami) model for integration testing."""

    def __init__(self):
        super(DummyGenTuModel, self).__init__()
        self.linear = nn.Linear(1, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Simple linear transformation for tsunami risk."""
        return torch.sigmoid(self.linear(x))
