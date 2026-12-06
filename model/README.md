# Golden model + assembler

- `asm.py`  — assembler: `python3 asm.py ../programs/uart_tx.asm`
- `sim.py`  — cycle-accurate reference model. The RTL must match it cycle for cycle.
- `test_model.py` — self-tests: `python3 test_model.py` (or `python3 -m pytest -q`)

Tests: encoding, assembler errors, UART TX (decoded by an independent reference decoder),
SPI mode 0 loopback, CRC-8/SMBUS check value (0xF4), cross-engine flags, fractional divider.
