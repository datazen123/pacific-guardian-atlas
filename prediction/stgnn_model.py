"""
Spatial-Temporal Graph Neural Network (ST-GNN) for infrastructure cascade prediction.

Nodes: Buildings, water mains, power substations.
Edges: Infrastructure dependencies.
Updates: Real-time sensor input → predict next 30min cascade.
Output: Risk scores per location.

Temporal resolution: 1 minute steps, 30-minute horizon.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
from typing import Tuple, Optional, List, Dict
import math


class GraphAttentionLayer(nn.Module):
    """Multi-head graph attention layer with spatial weighting."""

    def __init__(self, in_features: int, out_features: int, heads: int = 4, dropout: float = 0.1):
        super(GraphAttentionLayer, self).__init__()
        self.in_features = in_features
        self.out_features = out_features
        self.heads = heads
        self.dim_per_head = out_features // heads

        assert out_features % heads == 0, "out_features must be divisible by heads"

        # Linear projections
        self.linear_q = nn.Linear(in_features, out_features)
        self.linear_k = nn.Linear(in_features, out_features)
        self.linear_v = nn.Linear(in_features, out_features)
        self.linear_out = nn.Linear(out_features, out_features)

        self.dropout = nn.Dropout(dropout)
        self.scale = math.sqrt(self.dim_per_head)

    def forward(
        self,
        x: torch.Tensor,  # (batch, num_nodes, in_features)
        adj: torch.Tensor,  # (batch, num_nodes, num_nodes) or (num_nodes, num_nodes)
        mask: Optional[torch.Tensor] = None,
    ) -> torch.Tensor:
        """
        Args:
            x: Node features
            adj: Adjacency matrix (sparse or dense)
            mask: Optional attention mask

        Returns:
            Updated node features (batch, num_nodes, out_features)
        """
        batch_size, num_nodes, _ = x.shape

        # Linear projections
        Q = self.linear_q(x)  # (batch, num_nodes, out_features)
        K = self.linear_k(x)
        V = self.linear_v(x)

        # Reshape for multi-head attention
        Q = Q.view(batch_size, num_nodes, self.heads, self.dim_per_head).transpose(1, 2)
        K = K.view(batch_size, num_nodes, self.heads, self.dim_per_head).transpose(1, 2)
        V = V.view(batch_size, num_nodes, self.heads, self.dim_per_head).transpose(1, 2)

        # Compute attention scores
        scores = torch.matmul(Q, K.transpose(-2, -1)) / self.scale
        # (batch, heads, num_nodes, num_nodes)

        # Apply adjacency mask (only attend to neighbors)
        if adj.dim() == 2:
            adj = adj.unsqueeze(0).unsqueeze(0)  # (1, 1, num_nodes, num_nodes)
        elif adj.dim() == 3:
            adj = adj.unsqueeze(1)  # (batch, 1, num_nodes, num_nodes)

        scores = scores.masked_fill(adj == 0, float("-inf"))

        # Softmax
        attn = torch.softmax(scores, dim=-1)
        attn = self.dropout(attn)

        # Apply attention to values
        out = torch.matmul(attn, V)  # (batch, heads, num_nodes, dim_per_head)
        out = out.transpose(1, 2).contiguous()  # (batch, num_nodes, heads, dim_per_head)
        out = out.view(batch_size, num_nodes, self.out_features)

        # Output projection
        out = self.linear_out(out)
        return out


class TemporalConvBlock(nn.Module):
    """Temporal convolution with residual connection."""

    def __init__(self, in_channels: int, out_channels: int, kernel_size: int = 3, dilation: int = 1):
        super(TemporalConvBlock, self).__init__()
        padding = dilation * (kernel_size - 1) // 2

        self.conv = nn.Conv1d(
            in_channels, out_channels, kernel_size, padding=padding, dilation=dilation
        )
        self.norm = nn.BatchNorm1d(out_channels)
        self.activation = nn.ReLU()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        Args:
            x: (batch, channels, time_steps)

        Returns:
            (batch, out_channels, time_steps)
        """
        out = self.conv(x)
        out = self.norm(out)
        return self.activation(out)


class STGNNLayer(nn.Module):
    """Single spatial-temporal GNN layer."""

    def __init__(
        self,
        node_dim: int,
        hidden_dim: int,
        num_nodes: int,
        temporal_kernel: int = 3,
        attn_heads: int = 4,
        dropout: float = 0.1,
    ):
        super(STGNNLayer, self).__init__()
        self.node_dim = node_dim
        self.hidden_dim = hidden_dim
        self.num_nodes = num_nodes

        # Spatial: Graph attention
        self.spatial_attn = GraphAttentionLayer(node_dim, hidden_dim, heads=attn_heads, dropout=dropout)

        # Temporal: 1D convolution on time axis
        self.temporal_conv = TemporalConvBlock(hidden_dim, hidden_dim, kernel_size=temporal_kernel)

        # Fusion
        self.fusion = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
        )

        # Layer normalization
        self.norm = nn.LayerNorm(hidden_dim)

    def forward(
        self,
        x_nodes: torch.Tensor,  # (batch, time_steps, num_nodes, node_dim)
        x_temporal: torch.Tensor,  # (batch, time_steps, num_nodes, hidden_dim) from previous layer
        adj: torch.Tensor,  # (num_nodes, num_nodes)
    ) -> torch.Tensor:
        """
        Args:
            x_nodes: Node features over time
            x_temporal: Temporal features from previous layer
            adj: Adjacency matrix

        Returns:
            Updated node features (batch, time_steps, num_nodes, hidden_dim)
        """
        batch_size, time_steps, num_nodes, _ = x_nodes.shape

        # Spatial attention at each timestep
        spatial_out = []
        for t in range(time_steps):
            x_t = x_nodes[:, t]  # (batch, num_nodes, node_dim)
            out_t = self.spatial_attn(x_t, adj)  # (batch, num_nodes, hidden_dim)
            spatial_out.append(out_t)

        spatial_features = torch.stack(spatial_out, dim=1)  # (batch, time_steps, num_nodes, hidden_dim)

        # Temporal convolution
        batch_size, time_steps, num_nodes, hidden_dim = spatial_features.shape
        x_temporal_flat = spatial_features.view(batch_size * num_nodes, hidden_dim, time_steps)
        temporal_features = self.temporal_conv(x_temporal_flat)  # (batch*num_nodes, hidden_dim, time_steps)
        temporal_features = temporal_features.view(batch_size, num_nodes, hidden_dim, time_steps)
        temporal_features = temporal_features.permute(0, 3, 1, 2)  # (batch, time_steps, num_nodes, hidden_dim)

        # Fusion of spatial and temporal
        combined = torch.cat([spatial_features, temporal_features], dim=-1)
        fused = self.fusion(combined)
        fused = self.norm(fused + spatial_features)

        return fused


class STGNNModel(nn.Module):
    """
    Spatial-Temporal Graph Neural Network for infrastructure cascades.

    Predicts 30-minute cascade risk at 1-minute granularity.
    """

    def __init__(
        self,
        num_nodes: int = 256,  # Buildings + water mains + substations
        node_feature_dim: int = 16,  # Per-node input features (acceleration, pressure, etc.)
        hidden_dim: int = 64,
        output_dim: int = 4,  # pressure_change, shear_stress, water_damage, power_failure
        num_layers: int = 3,
        temporal_length: int = 30,  # 30 minutes history
        prediction_horizon: int = 30,  # Predict 30 minutes ahead
        attn_heads: int = 4,
        dropout: float = 0.1,
    ):
        super(STGNNModel, self).__init__()
        self.num_nodes = num_nodes
        self.node_feature_dim = node_feature_dim
        self.hidden_dim = hidden_dim
        self.output_dim = output_dim
        self.temporal_length = temporal_length
        self.prediction_horizon = prediction_horizon

        # Input projection
        self.input_proj = nn.Linear(node_feature_dim, hidden_dim)

        # ST-GNN layers
        self.stgnn_layers = nn.ModuleList([
            STGNNLayer(
                node_dim=hidden_dim if i > 0 else node_feature_dim,
                hidden_dim=hidden_dim,
                num_nodes=num_nodes,
                attn_heads=attn_heads,
                dropout=dropout,
            )
            for i in range(num_layers)
        ])

        # Temporal decoder (predicts ahead)
        self.decoder = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, prediction_horizon * output_dim),
        )

        # Node-level risk head
        self.risk_head = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Linear(hidden_dim // 2, output_dim),
            nn.Sigmoid(),
        )

        self.register_buffer("node_type_encoding", self._create_node_type_encoding())

    def _create_node_type_encoding(self) -> torch.Tensor:
        """Create one-hot encoding for node types."""
        # Assume: first 50 buildings, next 100 water mains, next 50 power substations, rest misc
        building_mask = torch.zeros(self.num_nodes, 3)
        building_mask[:50, 0] = 1  # Building
        building_mask[50:150, 1] = 1  # Water main
        building_mask[150:200, 2] = 1  # Power substation
        return building_mask

    def forward(
        self,
        x: torch.Tensor,  # (batch, time_steps, num_nodes, node_feature_dim)
        adj: torch.Tensor,  # (num_nodes, num_nodes)
        node_positions: Optional[torch.Tensor] = None,  # (num_nodes, 2) lat/lon
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        Args:
            x: Node features over time
            adj: Adjacency matrix (infrastructure dependencies)
            node_positions: Optional spatial positions for distance weighting

        Returns:
            (predictions, risk_scores)
            predictions: (batch, prediction_horizon, num_nodes, output_dim)
            risk_scores: (batch, num_nodes, output_dim)
        """
        batch_size, time_steps, num_nodes, _ = x.shape

        # Add node type encoding
        node_types = self.node_type_encoding.to(x.device)
        x_with_types = x + node_types.unsqueeze(0).unsqueeze(0)

        # Spatial distance weighting if positions provided
        if node_positions is not None:
            dist_matrix = self._compute_distance_matrix(node_positions)
            # Weight adjacency by distance decay
            adj = adj * torch.exp(-dist_matrix / 100.0)

        # Apply ST-GNN layers
        x_prev = x_with_types
        x_temporal = torch.zeros(batch_size, time_steps, num_nodes, self.hidden_dim, device=x.device)

        for layer in self.stgnn_layers:
            x_prev = layer(x_prev, x_temporal, adj)
            x_temporal = x_prev

        # (batch, time_steps, num_nodes, hidden_dim)

        # Temporal prediction (use last timestep)
        x_last = x_temporal[:, -1]  # (batch, num_nodes, hidden_dim)

        # Decode to predictions
        predictions_flat = self.decoder(x_last)  # (batch, num_nodes, prediction_horizon * output_dim)
        predictions = predictions_flat.view(batch_size, num_nodes, self.prediction_horizon, self.output_dim)
        predictions = predictions.permute(0, 2, 1, 3)  # (batch, prediction_horizon, num_nodes, output_dim)

        # Risk scores
        risk_scores = self.risk_head(x_last)  # (batch, num_nodes, output_dim)

        return predictions, risk_scores

    def _compute_distance_matrix(self, positions: torch.Tensor) -> torch.Tensor:
        """Compute pairwise Euclidean distances."""
        # positions: (num_nodes, 2)
        diffs = positions.unsqueeze(1) - positions.unsqueeze(0)  # (num_nodes, num_nodes, 2)
        dists = torch.norm(diffs, dim=-1)  # (num_nodes, num_nodes)
        return dists


class STGNNLightweight(nn.Module):
    """Lightweight ST-GNN for real-time inference."""

    def __init__(
        self,
        num_nodes: int = 128,
        node_feature_dim: int = 8,
        hidden_dim: int = 32,
        output_dim: int = 4,
        num_layers: int = 2,
        prediction_horizon: int = 30,
    ):
        super(STGNNLightweight, self).__init__()
        self.num_nodes = num_nodes
        self.output_dim = output_dim
        self.prediction_horizon = prediction_horizon

        self.input_proj = nn.Linear(node_feature_dim, hidden_dim)

        self.stgnn_layers = nn.ModuleList([
            STGNNLayer(
                node_dim=hidden_dim if i > 0 else node_feature_dim,
                hidden_dim=hidden_dim,
                num_nodes=num_nodes,
                attn_heads=2,
                dropout=0.05,
            )
            for i in range(num_layers)
        ])

        self.decoder = nn.Linear(hidden_dim, prediction_horizon * output_dim)
        self.risk_head = nn.Sequential(
            nn.Linear(hidden_dim, output_dim),
            nn.Sigmoid(),
        )

    def forward(
        self,
        x: torch.Tensor,
        adj: torch.Tensor,
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        batch_size, time_steps, num_nodes, _ = x.shape

        x_temporal = x
        for layer in self.stgnn_layers:
            x_temporal = layer(x_temporal, x_temporal, adj)

        x_last = x_temporal[:, -1]

        predictions_flat = self.decoder(x_last)
        predictions = predictions_flat.view(batch_size, num_nodes, self.prediction_horizon, self.output_dim)
        predictions = predictions.permute(0, 2, 1, 3)

        risk_scores = self.risk_head(x_last)

        return predictions, risk_scores
