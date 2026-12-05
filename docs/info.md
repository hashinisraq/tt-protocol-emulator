<!---
This file is used to generate your project datasheet.
-->

## How it works

A programmable protocol emulator. Small pin engines run firmware,
loaded by a host over SPI, to implement UART, SPI, I2C and other
protocols in software instead of fixed hardware blocks.

Work in progress: currently a placeholder design.

## How to test

1. Hold rst_n low, then release it.
2. Load a program over the host SPI pins:
   ui[0]=SCK, ui[1]=CS_N, ui[2]=MOSI, uo[7]=MISO.
3. Observe protocol activity on the GPIO pins.

## External hardware

None required. I2C needs pull-up resistors on the uio pins it uses.