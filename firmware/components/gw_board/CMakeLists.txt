# The board: real I2C and GPIO on a Heltec, or the UART tunnel to sim/boardsim.py in QEMU.
idf_component_register(SRCS "src/board_hw.c" "src/board_sim.c"
                       INCLUDE_DIRS "include"
                       REQUIRES gw_core
                       PRIV_REQUIRES esp_driver_i2c esp_driver_gpio esp_driver_uart esp_driver_spi esp_hw_support esp_timer esp_rom
                                     freertos log)
