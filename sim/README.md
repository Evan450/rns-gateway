# rns-gateway board simulator

The board simulator for running the gateway firmware in Espressif's QEMU:

- `devices.py`: register-level models of the carrier's and lights board's chips.
- `boardsim.py`: the UART tunnel to them, and the power supply.
- `radio.py`: an SX1262 at command level, the air between radios, and `RNodePeer`, another radio speaking RNode's frame format.
- `make_lora_fixture.py`, `lora_announces.json`: two real announces made with Python RNS 1.6.2 (one fits a LoRa frame, one needs two), for the LoRa emulator test. Rerun it in WSL under RNS 1.6.
- `test_emulator.py`: the emulator tests.
- `test_rns.py`: the Reticulum stack's selftest on the emulated chip, checked against Python RNS.
- `rns_vectors.py`: writes that selftest's expected values with Python RNS (run it under RNS 1.6; it also checks a stamp the chip mined, with `--check`).
- `optim_eval.py`, `optim_report.md`, `test_optim_eval.py`: the WiFi timeout optimizer's evaluation on simulated traffic, its results, and a regression test.

How it works, how to build the firmware for it, and what it found are all in [../firmware/README.md](../firmware/README.md#the-emulator). The Reticulum checks are under [Reticulum stack](../firmware/README.md#reticulum-stack), the optimizer under [WiFi timeout optimizer](../firmware/README.md#wifi-timeout-optimizer), the radio under [LoRa](../firmware/README.md#lora).
