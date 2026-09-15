"""
Fourier Neural Operator (FNO) for seismic-to-infrastructure prediction.

Takes P-wave seismic data and sensor grid as input.
Outputs water pressure collapse, building shear stress, grid cascade predictions.

Architecture optimized for < 500ms inference on single GPU.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
from typing import Tuple, Optional, List
import math


class SpectralConv2d(nn.Module):
    """
    2D Spectral Convolution in Fourier space.

    Applies learned linear transformations in Fourier space,
    capturing global dependencies efficiently.
    """

    def __init__(self, in_channels: int, out_channels: int, modes1: int, modes2: int):
        super(SpectralConv2d, self).__init__()
        self.in_channels = in_channels
        self.out_channels = out_channels
        self.modes1 = modes1
        self.modes2 = modes2

        # Initialize Fourier coefficients
        self.scale = (1 / (in_channels * out_channels))
        self.weights1 = nn.Parameter(
            self.scale * torch.randn(in_channels, out_channels, self.modes1, self.modes2, dtype=torch.cfloat)
        )
        self.weights2 = nn.Parameter(
            self.scale * torch.randn(in_channels, out_channels, self.modes1, self.modes2, dtype=torch.cfloat)
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        Args:
            x: Input tensor of shape (batch, channels, height, width)

        Returns:
            Output tensor of shape (batch, out_channels, height, width)
        """
        batchsize = x.shape[0]

        # FFT
        x_ft = torch.fft.rfft2(x)

        # Multiply by weights in Fourier space
        out_ft = torch.zeros(
            batchsize, self.out_channels, x.size(-2), x.size(-1) // 2 + 1,
            dtype=torch.cfloat, device=x.device
        )

        out_ft[:, :, :self.modes1, :self.modes2] = torch.einsum(
            "bixy,ioxy->boxy",
            x_ft[:, :, :self.modes1, :self.modes2],
            self.weights1
        )
        out_ft[:, :, -self.modes1:, :self.modes2] = torch.einsum(
            "bixy,ioxy->boxy",
            x_ft[:, :, -self.modes1:, :self.modes2],
            self.weights2
        )

        # IFFT
        x_out = torch.fft.irfft2(out_ft, s=(x.size(-2), x.size(-1)))
        return x_out


class FNOBlock(nn.Module):
    """Single FNO block combining spectral + spatial processing."""

    def __init__(self, channels: int, modes: Tuple[int, int], dropout: float = 0.1):
        super(FNOBlock, self).__init__()
        self.spectral_conv = SpectralConv2d(channels, channels, modes[0], modes[1])
        self.conv = nn.Conv2d(channels, channels, 1)
        self.dropout = nn.Dropout2d(p=dropout)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Spectral convolution + residual + pointwise conv."""
        x1 = self.spectral_conv(x)
        x1 = x1 + x  # Residual
        x2 = self.conv(x1)
        return self.dropout(x1 + x2)


class FNOModel(nn.Module):
    """
    Fourier Neural Operator for seismic prediction.

    Processes:
    - P-wave velocity data
    - Sensor grid measurements

    Outputs:
    - Water pressure changes
    - Building shear stress
    - Infrastructure cascade risk
    """

    def __init__(
        self,
        in_channels: int = 4,  # 3 P-wave components + 1 sensor grid
        out_channels: int = 3,  # pressure, shear_stress, cascade_risk
        hidden_dim: int = 64,
        num_blocks: int = 4,
        modes: Tuple[int, int] = (16, 16),
        dropout: float = 0.1,
        grid_size: Tuple[int, int] = (128, 128),
    ):
        super(FNOModel, self).__init__()
        self.in_channels = in_channels
        self.out_channels = out_channels
        self.hidden_dim = hidden_dim
        self.grid_size = grid_size
        self.modes = modes

        # Input projection to hidden dimension
        # Input: 4 channels + 6 positional encoding channels = 10 total
        self.input_proj = nn.Conv2d(in_channels + 6, hidden_dim, 1)

        # FNO layers
        self.fno_layers = nn.ModuleList([
            FNOBlock(hidden_dim, modes, dropout) for _ in range(num_blocks)
        ])

        # Lifting layer (mixing spatial info at multiple scales)
        self.lift1 = nn.Conv2d(hidden_dim, hidden_dim, 3, padding=1)
        self.lift2 = nn.Conv2d(hidden_dim, hidden_dim, 3, padding=1)

        # Output projection
        self.output_proj = nn.Sequential(
            nn.Conv2d(hidden_dim, hidden_dim, 1),
            nn.ReLU(),
            nn.Conv2d(hidden_dim, out_channels, 1)
        )

        # Learnable positional encoding
        self.register_buffer(
            "pos_encoding",
            self._create_pos_encoding(grid_size)
        )

    def _create_pos_encoding(self, grid_size: Tuple[int, int]) -> torch.Tensor:
        """Create positional encoding for spatial grid."""
        h, w = grid_size
        y = torch.linspace(0, 1, h, dtype=torch.float32).unsqueeze(1).repeat(1, w)
        x = torch.linspace(0, 1, w, dtype=torch.float32).unsqueeze(0).repeat(h, 1)

        # Sinusoidal encoding
        pos_y = torch.stack([
            torch.sin(2 * math.pi * k * y) for k in range(1, 4)
        ])  # (3, h, w)
        pos_x = torch.stack([
            torch.sin(2 * math.pi * k * x) for k in range(1, 4)
        ])  # (3, h, w)

        return torch.cat([pos_y, pos_x], dim=0).unsqueeze(0)  # (1, 6, h, w)

    def forward(
        self,
        x: torch.Tensor,
        sensor_mask: Optional[torch.Tensor] = None,
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """
        Args:
            x: Input tensor (batch, channels, height, width)
               Channels: [vx, vy, vz, sensor_grid]
            sensor_mask: Optional mask for sensor locations (batch, 1, height, width)

        Returns:
            (pressure_change, shear_stress, cascade_risk)
            Each of shape (batch, height, width)
        """
        batch_size = x.size(0)

        # Add positional encoding
        pos = self.pos_encoding.expand(batch_size, -1, -1, -1)
        x = torch.cat([x, pos], dim=1)

        # Project to hidden dimension
        x = self.input_proj(x)

        # Apply FNO layers
        for fno_layer in self.fno_layers:
            x = fno_layer(x)

        # Lifting layers (local refinement)
        x = x + F.relu(self.lift1(x))
        x = x + F.relu(self.lift2(x))

        # Output projection
        out = self.output_proj(x)  # (batch, 3, height, width)

        # Split outputs
        pressure = out[:, 0]  # (batch, height, width)
        shear_stress = out[:, 1]
        cascade_risk = torch.sigmoid(out[:, 2])  # Normalize to [0, 1]

        return pressure, shear_stress, cascade_risk

    def get_flops(self) -> int:
        """Estimate FLOPs for latency prediction."""
        # Rough estimate: FFT + spectral ops + convs
        h, w = self.grid_size
        modes = self.modes[0] * self.modes[1]
        fft_ops = h * w * math.log2(h * w) * self.hidden_dim
        spectral_ops = 2 * modes * self.hidden_dim ** 2 * len(self.fno_layers)
        conv_ops = h * w * self.hidden_dim ** 2 * len(self.fno_layers)
        return int(fft_ops + spectral_ops + conv_ops)


class FNOLightweight(nn.Module):
    """
    Lightweight FNO variant for real-time inference.
    Reduces modes, depth, and hidden dimensions for < 100ms latency.
    """

    def __init__(
        self,
        in_channels: int = 4,
        out_channels: int = 3,
        hidden_dim: int = 32,
        num_blocks: int = 2,
        modes: Tuple[int, int] = (8, 8),
        grid_size: Tuple[int, int] = (64, 64),
    ):
        super(FNOLightweight, self).__init__()
        self.in_channels = in_channels
        self.out_channels = out_channels

        # Input projection: 4 channels + 2 pos encoding = 6 total
        self.input_proj = nn.Conv2d(in_channels + 2, hidden_dim, 1)

        self.fno_layers = nn.ModuleList([
            FNOBlock(hidden_dim, modes, dropout=0.05) for _ in range(num_blocks)
        ])

        self.output_proj = nn.Sequential(
            nn.Conv2d(hidden_dim, hidden_dim, 1),
            nn.ReLU(),
            nn.Conv2d(hidden_dim, out_channels, 1)
        )

        self.register_buffer(
            "pos_encoding",
            self._create_pos_encoding(grid_size)
        )

    def _create_pos_encoding(self, grid_size: Tuple[int, int]) -> torch.Tensor:
        h, w = grid_size
        y = torch.linspace(0, 1, h).unsqueeze(1).repeat(1, w)
        x = torch.linspace(0, 1, w).unsqueeze(0).repeat(h, 1)
        pos = torch.stack([y, x], dim=0).unsqueeze(0)
        return pos

    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        batch_size = x.size(0)
        pos = self.pos_encoding.expand(batch_size, -1, -1, -1)
        x = torch.cat([x, pos], dim=1)

        x = self.input_proj(x)
        for fno_layer in self.fno_layers:
            x = fno_layer(x)

        out = self.output_proj(x)
        pressure = out[:, 0]
        shear_stress = out[:, 1]
        cascade_risk = torch.sigmoid(out[:, 2])

        return pressure, shear_stress, cascade_risk
