idf_component_register(SRCS "main.c" "ident.c" "net.c" "visitors.c" "wifi.c" "sd.c" "booth_files.c"
                       PRIV_REQUIRES gw_core gw_board microreticulum nvs_flash esp_netif esp_eth esp_event
                                     esp_http_server esp_timer esp_system log esp_wifi
                                     bootloader_support esp_hw_support esp_pm
                                     fatfs sdmmc esp_driver_sdmmc esp_driver_gpio)
