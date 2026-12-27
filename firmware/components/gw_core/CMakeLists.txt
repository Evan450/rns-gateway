# Plain C, no ESP-IDF calls: the same sources build into the host tests.
idf_component_register(SRCS "src/gw_ioexp.c" "src/gw_power.c" "src/gw_lights.c"
                            "src/gw_ina228.c" "src/gw_battery.c" "src/gw_lowbatt.c" "src/gw_optim.c" "src/gw_relay.c" "src/gw_dns.c"
                            "src/gw_rnode.c" "src/gw_lora.c" "src/gw_mesht.c" "src/gw_rnsframe.c"
                       INCLUDE_DIRS "include")
