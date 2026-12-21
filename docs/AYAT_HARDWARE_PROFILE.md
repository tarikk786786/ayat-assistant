# AYAT Hardware Profile & Resource Targets

- **Target Hardware**:
  - CPU: Intel Core i5 3rd generation
  - RAM: 8 GB
  - GPU: 1 GB (no dedicated GPU inference required)
  - OS: Windows PC
  - Storage: Limited
- **Optimization Targets** (verified via `psutil` and `core/resource_governor.py`):
  - Idle RAM: 150–350 MB
  - Active RAM: < 800 MB
  - Idle CPU: < 3%
  - Startup: < 5 seconds
  - Mandatory paid infrastructure: `$0`
- **Resource Governor Modes** (`core/resource_governor.py`):
  - `normal`: Full animations, standard polling
  - `balanced`: Moderate polling when system RAM >= 75% or CPU >= 60%
  - `low_power`: Reduced animations/polling when system RAM >= 85% or CPU >= 80%
  - `critical_memory`: Minimal background work when system RAM >= 92% (preserves voice, memory, security; never terminates unrelated user apps)
