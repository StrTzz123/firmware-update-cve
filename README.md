# Firmware Update Verification Security Advisories (`firmware-update-cve`)

This repository archives **171 audited firmware update verification security reports** across **99 embedded Linux / IoT / networking vendors**, including static reverse-engineering evidence, PoC verification scripts (`poc/`), rendered code/console screenshots (`image/`), and QEMU full-system / user-mode dynamic emulation records (`emulation_evidence/`).

- **Total Audited Reports**: **171**
- **Verification Status**: `confirmed`: **148** | `partially_confirmed`: **11** | `needs_review`: **8** | `not_cve` (negative controls / refuted): **4**
- **Peer-Review Quality Grades (`kimi-k3.2-flash`)**: `GOOD`: **17** | `MINOR_ISSUES`: **149** | `MAJOR_ISSUES`: **5** | `INVALID_OR_BROKEN`: **0**

## `confirmed` (148)

| ID | Vendor | Product | CWE | CVSS 3.1 | Emulation | Report |
|---|---|---|---|---|---|---|
| `B05-02` | Advantech | ICR-4400 Series (ICR-440x, firmware 6.5.4 2025-07-22) | `CWE-59, CWE-347` | `8.1` | `user_mode/confirmed` | [Advantech/ICR-4400_Series_ICR-440x_fw_6.5.4_2025-07-22__B05-02](Advantech/ICR-4400_Series_ICR-440x_fw_6.5.4_2025-07-22__B05-02/README.md) |
| `B06-22` | AirLive | AC-1200R | `CWE-347, CWE-353` | `6.8` | `full_system/partially_confirmed` | [AirLive/AC-1200R__B06-22](AirLive/AC-1200R__B06-22/README.md) |
| `B03-30` | Akuvox | E12S (E12 V1.0 Firmware, 12.30.2.102) | `CWE-347, CWE-923` | `8.1` | `full_system/confirmed` | [Akuvox/E12S_E12_V1.0_Firmware__B03-30](Akuvox/E12S_E12_V1.0_Firmware__B03-30/README.md) |
| `B07-23` | AVer | TR211/TR315/TR335/PTZ V2 Series | `CWE-347, CWE-321` | `7.2` | `full_system/confirmed` | [AVer/TR211_TR315_TR335_PTZ_V2_Series__B07-23](AVer/TR211_TR315_TR335_PTZ_V2_Series__B07-23/README.md) |
| `B03-16` | B-Optix | BO-RT622-G31 | `CWE-347, CWE-494` | `8.8` | `full_system/confirmed` | [B-Optix/BO-RT622-G31__B03-16](B-Optix/BO-RT622-G31__B03-16/README.md) |
| `B09-13` | Barix | Exstreamer (Streaming Client Firmware 3.22) | `CWE-347, CWE-306` | `7.2` | `user_mode/confirmed` | [Barix/Exstreamer_Streaming_Client_Firmware_3.22__B09-13](Barix/Exstreamer_Streaming_Client_Firmware_3.22__B09-13/README.md) |
| `B16-24` | BAS-IP | AV-04SD | `CWE-494, CWE-347` | `7.1` | `full_system/partially_confirmed` | [BAS-IP/AV-04SD__B16-24](BAS-IP/AV-04SD__B16-24/README.md) |
| `B10-25` | BDCOM | 3310B EPON ONU (BD_3314) 10.1.0B, build 2019-05 (BDCO v3 container: Boot ROM application bootstrap.bin, MIPS32 big-endian, link base 0x84000000, VxWorks boot 2015-10-26; runtime image VxWorks 5.5.1, 16,683,232 bytes; no Linux rootfs) | `CWE-494, CWE-345` | `7.1` | `user_mode/partially_confirmed` | [BDCOM/3310B_EPON_ONU_BD_3314__B10-25](BDCOM/3310B_EPON_ONU_BD_3314__B10-25/README.md) |
| `B02-23` | Beward | B102S | `CWE-347, CWE-354` | `7.2` | `full_system/confirmed` | [Beward/B102S__B02-23](Beward/B102S__B02-23/README.md) |
| `B09-22` | Beward | DS07P-LP | `CWE-347, CWE-345` | `7.2` | `full_system/confirmed` | [Beward/DS07P-LP__B09-22](Beward/DS07P-LP__B09-22/README.md) |
| `B08-17` | Biamp | Vidi 250 | `CWE-347, CWE-306` | `6.8` | `full_system/confirmed` | [Biamp/Vidi_250__B08-17](Biamp/Vidi_250__B08-17/README.md) |
| `B05-03` | BirdDog | MAKI Live | `CWE-78, CWE-347` | `7.2` | `full_system/confirmed` | [BirdDog/MAKI_Live__B05-03](BirdDog/MAKI_Live__B05-03/README.md) |
| `B06-15` | Bivocom | Bivocom TR321 industrial router (TR321-B: MT7628, Linux 3.10.14, OpenWrt 15.05, firmware 21.1.0.22; TR321-A: 21.1.1.50) | `CWE-347, CWE-345` | `7.2` | `full_system/confirmed` | [Bivocom/TR321__B06-15](Bivocom/TR321__B06-15/README.md) |
| `B06-16` | Bivocom | TG463 | `CWE-78, CWE-798` | `7.2` | `full_system/confirmed` | [Bivocom/TG463__B06-16](Bivocom/TG463__B06-16/README.md) |
| `B11-18` | Bosch Security | DIVAR network (V3.0.0.R.20190709, Dahua NVR5XXX-4K platform) | `CWE-798, CWE-347` | `9.8` | `full_system/confirmed` | [Bosch_Security/DIVAR_network__B11-18](Bosch_Security/DIVAR_network__B11-18/README.md) |
| `B06-04` | Brickcom | Brickcom v6 Series Cameras (GM813x platform, firmware v3.7.0.37R build 1, armel/uClibc) | `CWE-347, CWE-345` | `9.1` | `full_system/confirmed` | [Brickcom/v6_Series_Cameras__B06-04](Brickcom/v6_Series_Cameras__B06-04/README.md) |
| `B07-14` | BrightSign | BOS 8.2.82 (malibu platform) | `CWE-347` | `6.8` | `user_mode/confirmed` | [BrightSign/BOS_8.2.82_malibu_platform__B07-14](BrightSign/BOS_8.2.82_malibu_platform__B07-14/README.md) |
| `B15-04` | Bticino | Energy Manager Web Server PM1WS10 (FW 32.255.4.0.1) | `CWE-23, CWE-494` | `8.8` | `full_system/partially_confirmed` | [Bticino/Energy_Manager_Web_Server_PM1WS10_FW_32.255.4.0.1__B15-04](Bticino/Energy_Manager_Web_Server_PM1WS10_FW_32.255.4.0.1__B15-04/README.md) |
| `B13-23` | C-Data | FD704GW-DAG-Z760 (ZXIC CDTSNAND128H ONT, firmware V1.0.9; web server 'Mini web server 2.0 CDATA corp 2017.') | `CWE-798, CWE-306` | `5.3` | `full_system/partially_confirmed` | [C-Data/FD704GW-DAG-Z760__B13-23](C-Data/FD704GW-DAG-Z760__B13-23/README.md) |
| `B11-07` | Cambium | cnMatrix EX (EXTX) | `CWE-798, CWE-295` | `6.6` | `user_mode/confirmed` | [Cambium/cnMatrix_EX_EXTX__B11-07](Cambium/cnMatrix_EX_EXTX__B11-07/README.md) |
| `B11-08` | Cambium Networks | ePMP AX 5.6.0 (Qualcomm IPQ807x/IPQ5018, OpenWrt Chaos Calmer 15.05.1 base) | `CWE-347, CWE-306` | `7.5` | `full_system/partially_confirmed` | [Cambium/ePMP_AX__B11-08](Cambium/ePMP_AX__B11-08/README.md) |
| `B10-08` | Conceptronic | CH3HNAS (C05-328) | `CWE-347, CWE-306` | `9.8` | `full_system/confirmed` | [Conceptronic/CH3HNAS_C05-328__B10-08](Conceptronic/CH3HNAS_C05-328__B10-08/README.md) |
| `B13-06` | D-Link | DFL-870 | `CWE-347, CWE-494` | `7.2` | `user_mode/confirmed` | [D-Link/DFL-870__B13-06](D-Link/DFL-870__B13-06/README.md) |
| `B15-10` | D-Link | DIR-1260 | `CWE-295, CWE-494` | `7.1` | `full_system/partially_confirmed` | [D-Link/DIR-1260__B15-10](D-Link/DIR-1260__B15-10/README.md) |
| `B12-04` | D-Link | DIR-842 (DIR_842S_RT8197G, D-Link Russia build) | `CWE-321, CWE-328` | `8.8` | `full_system/confirmed` | [D-Link/DIR-842_DIR_842S_RT8197G_D-Link_Russia_build__B12-04](D-Link/DIR-842_DIR_842S_RT8197G_D-Link_Russia_build__B12-04/README.md) |
| `B12-05` | D-Link | DIR-878 (RU) 4.0.1 | `CWE-321, CWE-347` | `8.1` | `full_system/confirmed` | [D-Link/DIR-878__B12-05](D-Link/DIR-878__B12-05/README.md) |
| `B02-02` | D-Link | DNS-320L | `CWE-347, CWE-494` | `7.5` | `full_system/confirmed` | [D-Link/DNS-320L__B02-02](D-Link/DNS-320L__B02-02/README.md) |
| `B14-08` | D-Link | DNS-327L | `CWE-494, CWE-347` | `7.5` | `user_mode/confirmed` | [D-Link/DNS-327L__B14-08](D-Link/DNS-327L__B14-08/README.md) |
| `B02-26` | Dahua | DH-NVR608-32-4KS2 (DH-NVR6XX-4KS2 series, V3.210.0000.0.R.20170711, Linux 4.2.0 x86-64) | `CWE-347, CWE-345` | `8.1` | `full_system/confirmed` | [Dahua/DH-NVR608-32-4KS2__B02-26](Dahua/DH-NVR608-32-4KS2__B02-26/README.md) |
| `B09-26` | DCN | DCWS-6028-R2 | `CWE-306, CWE-912` | `6.8` | `full_system/confirmed` | [DCN/DCWS-6028-R2__B09-26](DCN/DCWS-6028-R2__B09-26/README.md) |
| `B06-26` | Digitus | DN-651154 (firmware V3.0.6.1_20260616.trx; U-Boot uImage 'S2100_4GP_2F_V1', Realtek SDK switch platform, Linux 3.18.24 initramfs, MIPS32r2 big-endian, uClibc 0.9.33) | `CWE-347, CWE-354` | `7.1` | `full_system/confirmed` | [Digitus/DN-651154__B06-26](Digitus/DN-651154__B06-26/README.md) |
| `B08-19` | Dinstar | C60U/C60UP/C60U-W/C60UP-W/C60U-T/C60UP-T | `CWE-347, CWE-345` | `7.2` | `full_system/confirmed` | [Dinstar/C60U_C60UP_C60U-W_C60UP-W_C60U-T_C60UP-T__B08-19](Dinstar/C60U_C60UP_C60U-W_C60UP-W_C60U-T_C60UP-T__B08-19/README.md) |
| `B04-08` | Dragino | LG308/LG301 | `CWE-1391, CWE-1188` | `8.8` | `full_system/confirmed` | [Dragino/LG308_LG301__B04-08](Dragino/LG308_LG301__B04-08/README.md) |
| `B04-07` | Dragino | LPS8N | `CWE-347, CWE-798` | `8.8` | `full_system/confirmed` | [Dragino/LPS8N__B04-07](Dragino/LPS8N__B04-07/README.md) |
| `B14-10` | DrayTek | VigorAP 912C | `CWE-1392, CWE-345` | `8.8` | `full_system/confirmed` | [DrayTek/VigorAP_912C__B14-10](DrayTek/VigorAP_912C__B14-10/README.md) |
| `B12-09` | DrayTek | VigorAP 918R | `CWE-1392, CWE-345` | `8.8` | `full_system/partially_confirmed` | [DrayTek/VigorAP_918R__B12-09](DrayTek/VigorAP_918R__B12-09/README.md) |
| `B16-01` | DrayTek | VigorSwitch G1282 | `CWE-78, CWE-22` | `6.8` | `user_mode/confirmed` | [DrayTek/VigorSwitch_G1282__B16-01](DrayTek/VigorSwitch_G1282__B16-01/README.md) |
| `B02-21` | Eltex | SMG-1016M | `CWE-347, CWE-345` | `7.5` | `full_system/confirmed` | [Eltex/SMG-1016M__B02-21](Eltex/SMG-1016M__B02-21/README.md) |
| `B09-28` | Eltex | SMG-200 | `CWE-347, CWE-345` | `7.1` | `full_system/confirmed` | [Eltex/SMG-200__B09-28](Eltex/SMG-200__B09-28/README.md) |
| `B09-29` | Eltex | SMG-500 | `CWE-347, CWE-798` | `8.8` | `full_system/confirmed` | [Eltex/SMG-500__B09-29](Eltex/SMG-500__B09-29/README.md) |
| `B13-25` | Enfortech | Router AX3000 | `CWE-347` | `7.2` | `user_mode/confirmed` | [Enfortech/Router_AX3000__B13-25](Enfortech/Router_AX3000__B13-25/README.md) |
| `B07-16` | EnGenius | EWS377AP v3 | `CWE-345, CWE-494` | `7.5` | `full_system/confirmed` | [EnGenius/EWS377AP_v3__B07-16](EnGenius/EWS377AP_v3__B07-16/README.md) |
| `B05-06` | Epiphan | Pearl Mini | `CWE-347, CWE-345` | `7.2` | `full_system/confirmed` | [Epiphan/Pearl_Mini__B05-06](Epiphan/Pearl_Mini__B05-06/README.md) |
| `B05-05` | Epiphan | Pearl Nano | `CWE-347, CWE-345` | `8.1` | `full_system/confirmed` | [Epiphan/Pearl_Nano__B05-05](Epiphan/Pearl_Nano__B05-05/README.md) |
| `B16-15` | Fanvil | i62 (video door phone, /etc/product 3941; SigmaStar SoC, Linux 4.9.84, ARMv7 hard-float, uClibc 1.0.26) | `CWE-494, CWE-306` | `8.1` | `full_system/confirmed` | [Fanvil/i62__B16-15](Fanvil/i62__B16-15/README.md) |
| `B10-16` | Fanvil | X210 | `CWE-347, CWE-306` | `7.5` | `full_system/confirmed` | [Fanvil/X210__B10-16](Fanvil/X210__B10-16/README.md) |
| `B10-17` | Fanvil | X7 video phone (/etc/product 6926; Broadcom BCM911188SV 'x6', Wind River Linux, kernel 3.4.74, 32-bit little-endian ARM, glibc, UBIFS rootfs) | `CWE-306, CWE-347` | `7.5` | `full_system/partially_confirmed` | [Fanvil/X7__B10-17](Fanvil/X7__B10-17/README.md) |
| `B04-16` | FiberFox | Mini-4S | `CWE-345, CWE-494` | `6.8` | `full_system/confirmed` | [FiberFox/Mini-4S__B04-16](FiberFox/Mini-4S__B04-16/README.md) |
| `B05-13` | Flyingvoice | FTA5102E2 | `CWE-494, CWE-345` | `8.8` | `full_system/partially_confirmed` | [Flyingvoice/FTA5102E2__B05-13](Flyingvoice/FTA5102E2__B05-13/README.md) |
| `B15-24` | Flyingvoice | P23G | `CWE-494, CWE-345` | `6.8` | `full_system/partially_confirmed` | [Flyingvoice/P23G__B15-24](Flyingvoice/P23G__B15-24/README.md) |
| `B04-13` | Four-Faith | FR200-3x36 | `CWE-345, CWE-347` | `8.8` | `full_system/confirmed` | [Four-Faith/FR200-3x36__B04-13](Four-Faith/FR200-3x36__B04-13/README.md) |
| `B04-10` | GeoVision | GV-EBD4700 | `CWE-347, CWE-327` | `7.2` | `full_system/partially_confirmed` | [GeoVision/GV-EBD4700__B04-10](GeoVision/GV-EBD4700__B04-10/README.md) |
| `B15-26` | Htek | UC920U | `CWE-494, CWE-347` | `8.8` | `user_mode/partially_confirmed` | [Htek/UC920U__B15-26](Htek/UC920U__B15-26/README.md) |
| `B14-02` | Htek | UC923U | `CWE-306, CWE-494` | `8.1` | `full_system/confirmed` | [Htek/UC923U__B14-02](Htek/UC923U__B14-02/README.md) |
| `B05-18` | Instar | IN-5905HD | `CWE-347, CWE-345` | `7.2` | `full_system/confirmed` | [Instar/IN-5905HD__B05-18](Instar/IN-5905HD__B05-18/README.md) |
| `B05-19` | Instar | IN-6014HD | `CWE-347, CWE-345` | `7.2` | `full_system/confirmed` | [Instar/IN-6014HD__B05-19](Instar/IN-6014HD__B05-19/README.md) |
| `B06-07` | INSYS icom | EBW | `CWE-354, CWE-345` | `8.1` | `full_system/confirmed` | [INSYS_icom/EBW__B06-07](INSYS_icom/EBW__B06-07/README.md) |
| `B06-06` | INSYS icom | MoRoS2/MLR2/RSM (INSYS OS 2.12.22 + Monitoring App 2.6.3; Micrel KS8695, ARMv4T OABI userland, glibc) | `CWE-798, CWE-347` | `7.2` | `full_system/partially_confirmed` | [INSYS_icom/MoRoS2_MLR2_RSM__B06-06](INSYS_icom/MoRoS2_MLR2_RSM__B06-06/README.md) |
| `B06-11` | Kiloview | N40 | `CWE-347, CWE-798` | `9.8` | `full_system/confirmed` | [Kiloview/N40__B06-11](Kiloview/N40__B06-11/README.md) |
| `B06-12` | Kiloview | N40-Plus | `CWE-306` | `9.8` | `full_system/confirmed` | [Kiloview/N40-Plus__B06-12](Kiloview/N40-Plus__B06-12/README.md) |
| `B02-18` | Lantronix | G520 | `CWE-347` | `5.5` | `full_system/confirmed` | [Lantronix/G520__B02-18](Lantronix/G520__B02-18/README.md) |
| `B15-09` | LevelOne | A1D-504 IP camera (ACTi firmware A1D-504-S1.06.18-AC, HiSilicon Hi3516A, Linux 3.4.35) | `CWE-494, CWE-345` | `7.1` | `full_system/confirmed` | [LevelOne/A1D-504__B15-09](LevelOne/A1D-504__B15-09/README.md) |
| `B13-20` | LevelOne | FCS-4042 IP Camera (TGS_FCS-4042 bundle, ACTi A1D-500 platform; firmware A1D-500-V6.17.02-AC, also CFA-V6.16.05-A-L1) | `CWE-494, CWE-319` | `8.8` | `full_system/confirmed` | [LevelOne/FCS-4042_IP_Camera_TGS_FCS-4042_bundle_ACTi_A1D-500_platform__B13-20](LevelOne/FCS-4042_IP_Camera_TGS_FCS-4042_bundle_ACTi_A1D-500_platform__B13-20/README.md) |
| `B13-19` | LevelOne | WAB-8011 | `CWE-494, CWE-798` | `8.0` | `full_system/confirmed` | [LevelOne/WAB-8011__B13-19](LevelOne/WAB-8011__B13-19/README.md) |
| `B11-25` | LevelOne | WAC-2000 (Wireless Access Controller, MT7621; firmware WAC-2000-V1-Build20230426144318-EN, HW V1.1, SW V2.0) | `CWE-494, CWE-319` | `6.8` | `full_system/confirmed` | [LevelOne/WAC-2000__B11-25](LevelOne/WAC-2000__B11-25/README.md) |
| `B10-24` | LevelOne | WAP-8123 V2 | `CWE-798, CWE-347` | `8.8` | `full_system/confirmed` | [LevelOne/WAP-8123_V2__B10-24](LevelOne/WAP-8123_V2__B10-24/README.md) |
| `B02-03` | LevelOne | WAP-8131 (V1, firmware WAP-8131-V1-S-Build20221116092728-EN; Qualcomm IPQ6018, aarch64 musl, OpenWrt Chaos Calmer 15.05.1 / QSDK 2016.01, Linux 4.4.60) | `CWE-347, CWE-494` | `8.1` | `full_system/confirmed` | [LevelOne/WAP-8131__B02-03](LevelOne/WAP-8131__B02-03/README.md) |
| `B07-08` | LigoWave | LigoBASE PTMP (MA-1) | `CWE-78, CWE-306` | `8.1` | `full_system/confirmed` | [LigoWave/LigoBASE_PTMP_MA-1__B07-08](LigoWave/LigoBASE_PTMP_MA-1__B07-08/README.md) |
| `B08-04` | Linksys | LGS328C / LGS352C | `CWE-347, CWE-353` | `6.8` | `full_system/confirmed` | [Linksys/LGS328C_LGS352C__B08-04](Linksys/LGS328C_LGS352C__B08-04/README.md) |
| `B08-03` | Linksys | Velop MX5300 | `CWE-347, CWE-353` | `6.8` | `full_system/confirmed` | [Linksys/Velop_MX5300__B08-03](Linksys/Velop_MX5300__B08-03/README.md) |
| `B10-22` | Linksys | Velop MX8500 (MX8503) | `CWE-347, CWE-345` | `7.5` | `full_system/confirmed` | [Linksys/Velop_MX8500_MX8503__B10-22](Linksys/Velop_MX8500_MX8503__B10-22/README.md) |
| `B08-07` | Lorex | LNR300 Series 4/8-Channel NVR (LNR340/LNR380, firmware V2.2.7 build 131218, digicap.dav 2.2.7.9; Linux 2.6.37 TI DaVinci, ARMv7 EABI5, uClibc) | `CWE-347, CWE-354` | `7.5` | `full_system/partially_confirmed` | [Lorex/LNR300_Series_4_8-Channel_NVR__B08-07](Lorex/LNR300_Series_4_8-Channel_NVR__B08-07/README.md) |
| `B04-25` | Magewell | Ultra Stream HDMI | `CWE-494, CWE-347` | `7.1` | `full_system/partially_confirmed` | [Magewell/Ultra_Stream_HDMI__B04-25](Magewell/Ultra_Stream_HDMI__B04-25/README.md) |
| `B05-15` | Marshall | CV620-IP/CV620-NDI (Master firmware VHB124; Lumens design, TI DM8127 IPNC platform, ARMv7, Angstrom/eglibc 2.12) | `CWE-347, CWE-353` | `7.2` | `full_system/partially_confirmed` | [Marshall/CV620-IP_CV620-NDI__B05-15](Marshall/CV620-IP_CV620-NDI__B05-15/README.md) |
| `B06-13` | MENNEKES | AMTRON Xtra charging controller, HCC3 V1.13 (bare-metal Cortex-M4 image with Keil TcpNet web server / MHCP JSON API, TCP 25000) | `CWE-347, CWE-345` | `8.8` | `full_system/confirmed` | [MENNEKES/AMTRON_Xtra_HCC3__B06-13](MENNEKES/AMTRON_Xtra_HCC3__B06-13/README.md) |
| `B03-25` | Milesight | 4K/H.265 Series NVR (MS-Nxxxx-NxE) | `CWE-347, CWE-345` | `7.2` | `user_mode/confirmed` | [Milesight/4K_H.265_Series_NVR_MS-Nxxxx-NxE__B03-25](Milesight/4K_H.265_Series_NVR_MS-Nxxxx-NxE__B03-25/README.md) |
| `B10-20` | NETGEAR | Nighthawk RAX120 | `CWE-345` | `6.8` | `user_mode/confirmed` | [NETGEAR/Nighthawk_RAX120__B10-20](NETGEAR/Nighthawk_RAX120__B10-20/README.md) |
| `B13-08` | NETGEAR | ProSAFE FVS336Gv3 Gigabit Dual WAN SSL VPN Firewall, firmware 4.3.3-6 (fvs336gv3_v4.3.3-6.img: 64-byte NS01LTPA header + big-endian CramFS app partition; Cavium Octeon MIPS64r2 N32 big-endian, Linux 2.6.21.7-Cavium-Octeon, BusyBox 1.17.4, TeamF1/Kepler Lua-CGI web UI) | `CWE-494, CWE-347` | `7.2` | `full_system/partially_confirmed` | [NETGEAR/ProSAFE_FVS336Gv3__B13-08](NETGEAR/ProSAFE_FVS336Gv3__B13-08/README.md) |
| `B13-29` | Netis | MW5230 | `CWE-494, CWE-345` | `8.8` | `full_system/confirmed` | [Netis/MW5230__B13-29](Netis/MW5230__B13-29/README.md) |
| `B08-29` | Netis | NC21 (MTK V4.0) | `CWE-347, CWE-306` | `8.8` | `full_system/confirmed` | [Netis/NC21_MTK_V4.0__B08-29](Netis/NC21_MTK_V4.0__B08-29/README.md) |
| `B16-22` | NetModule | NG800 | `CWE-1392, CWE-287` | `9.8` | `full_system/confirmed` | [NetModule/NG800__B16-22](NetModule/NG800__B16-22/README.md) |
| `B12-17` | NetModule (Belden) | NB3800 (compatible: NB3701/NB3711, profile NETBOLT) | `CWE-1392, CWE-347` | `9.8` | `full_system/confirmed` | [NetModule_Belden/NB3800_compatible_NB3701_NB3711_profile_NETBOLT__B12-17](NetModule_Belden/NB3800_compatible_NB3701_NB3711_profile_NETBOLT__B12-17/README.md) |
| `B12-20` | Olimex | i.MX8M Plus (Buildroot, image buildroot-20261118-ddr3600_odt60_dbi) | `CWE-1392, CWE-798` | `8.8` | `full_system/confirmed` | [Olimex/i.MX8M_Plus_Buildroot_image_buildroot-20261118-ddr3600_odt60__B12-20](Olimex/i.MX8M_Plus_Buildroot_image_buildroot-20261118-ddr3600_odt60__B12-20/README.md) |
| `B16-18` | OpenVox (Fanvil OEM platform) | C220 | `CWE-494` | `7.2` | `full_system/partially_confirmed` | [OpenVox_Fanvil_OEM_platform/C220__B16-18](OpenVox_Fanvil_OEM_platform/C220__B16-18/README.md) |
| `B09-24` | Orion Networks | A26 | `CWE-347, CWE-345` | `7.5` | `user_mode/confirmed` | [Orion_Networks/A26__B09-24](Orion_Networks/A26__B09-24/README.md) |
| `B10-27` | Orion Networks | A28F | `CWE-347, CWE-345` | `7.2` | `user_mode/partially_confirmed` | [Orion_Networks/A28F__B10-27](Orion_Networks/A28F__B10-27/README.md) |
| `B10-26` | Orion Networks | A28X | `CWE-347, CWE-354` | `7.2` | `user_mode/partially_confirmed` | [Orion_Networks/A28X__B10-26](Orion_Networks/A28X__B10-26/README.md) |
| `B08-25` | Panabit | TANG r7p5 (FREE) | `CWE-829, CWE-295` | `8.1` | `full_system/confirmed` | [Panabit/Panabit_TANG_r7p5_FREE__B08-25](Panabit/Panabit_TANG_r7p5_FREE__B08-25/README.md) |
| `B04-18` | PBI | 3800D (DXP3800D digital head-end modulator, firmware 38DR003F / MAIN_VERSION 38PR003E PBIAPP:3E FPGA:0217 KERNEL:02 MODULES:02) | `CWE-347, CWE-538` | `8.8` | `full_system/partially_confirmed` | [PBI/3800D__B04-18](PBI/3800D__B04-18/README.md) |
| `B04-17` | PBI | DIH-1000X | `CWE-347, CWE-354` | `7.2` | `full_system/confirmed` | [PBI/DIH-1000X__B04-17](PBI/DIH-1000X__B04-17/README.md) |
| `B05-21` | Perle | IOLAN Rack (ARM, firmware IOLAN V 5.0.G4, U-Boot FIT image, Linux 4.4.32, ARMv7 hard-float glibc 2.21) | `CWE-347, CWE-494` | `7.2` | `full_system/confirmed` | [Perle/IOLAN_Rack__B05-21](Perle/IOLAN_Rack__B05-21/README.md) |
| `B11-22` | Planet | IGS-4215-16T2S (firmware 1.305b241008, image name 3.0.5.48161; Realtek RTL8380 SDK 3.2.0 switch build, Linux 2.6.19, MIPS32 big-endian, uClibc 0.9.28) | `CWE-494, CWE-345` | `7.1` | `full_system/confirmed` | [Planet/IGS-4215-16T2S__B11-22](Planet/IGS-4215-16T2S__B11-22/README.md) |
| `B14-15` | Planet | SGS-6310-24P4X 2.2.0F build 118865 (BDCOM 'matrix' platform: MIPS32 big-endian, VxWorks 6.5) | `CWE-494, CWE-798` | `8.8` | `user_mode/partially_confirmed` | [Planet/SGS-6310-24P4X__B14-15](Planet/SGS-6310-24P4X__B14-15/README.md) |
| `B15-06` | Planex | SZXG-0008IM-HC (firmware 1.1.0.25; Realtek SDK 3.2.0 switch build, Linux 3.18.24, MIPS32R2 big-endian, uClibc 0.9.33) | `CWE-494, CWE-798` | `7.1` | `full_system/confirmed` | [Planex/SZXG-0008IM-HC__B15-06](Planex/SZXG-0008IM-HC__B15-06/README.md) |
| `B08-08` | Polycom | VVX 250 OBi Edition | `CWE-347` | `5.9` | `full_system/partially_confirmed` | [Polycom/VVX_250_OBi_Edition__B08-08](Polycom/VVX_250_OBi_Edition__B08-08/README.md) |
| `B11-30` | POWERTONE | PWS-TS16G-250R | `CWE-78` | `8.8` | `full_system/confirmed` | [POWERTONE/PWS-TS16G-250R__B11-30](POWERTONE/PWS-TS16G-250R__B11-30/README.md) |
| `B05-08` | PTZOptics | PTZOptics Move SE 20X (V60SS_F63.HI, SOC 9.1.44, SigmaStar SoC, eMMC, armhf) | `CWE-347, CWE-345` | `7.2` | `user_mode/partially_confirmed` | [PTZOptics/PTZOptics_Move_SE_20X__B05-08](PTZOptics/PTZOptics_Move_SE_20X__B05-08/README.md) |
| `B05-07` | PTZOptics | PTZOptics NDI SDI G2 20X (firmware V600S_F2.HI_V6.3.29_24M_20250507, HiSilicon Hi3516A, kernel 3.4.35, ARM/uClibc) | `CWE-306, CWE-22` | `9.8` | `full_system/confirmed` | [PTZOptics/PTZOptics_NDI_SDI_G2_20X__B05-07](PTZOptics/PTZOptics_NDI_SDI_G2_20X__B05-07/README.md) |
| `B08-22` | QNAP | QGenie-103N | `CWE-306, CWE-347` | `8.8` | `full_system/partially_confirmed` | [QNAP/QGenie-103N__B08-22](QNAP/QGenie-103N__B08-22/README.md) |
| `B14-23` | QTECH | QSR-2200 (QSR-2200-10TBX-AC, firmware 1.2.2, aarch64, Baikal BM1000) | `CWE-494, CWE-798` | `8.8` | `user_mode/partially_confirmed` | [QTECH/QSR-2200_QSR-2200-10TBX-AC_fw_1.2.2__B14-23](QTECH/QSR-2200_QSR-2200-10TBX-AC_fw_1.2.2__B14-23/README.md) |
| `B16-12` | QTECH | QWP-86 (Wimark Firmware v1.14.0-e, OpenWrt 23.05 base, aarch64/musl) | `CWE-798, CWE-347` | `8.8` | `full_system/partially_confirmed` | [QTECH/QWP-86__B16-12](QTECH/QWP-86__B16-12/README.md) |
| `B08-13` | Reolink | NVS4 | `CWE-347, CWE-78` | `6.8` | `full_system/confirmed` | [Reolink/NVS4__B08-13](Reolink/NVS4__B08-13/README.md) |
| `B07-24` | Ricoh | SP C261SF/C260SFL (firmware V1.25, boot loader V1.01; Ricoh ZOLO6 / Sigma Quatro5300 SoC, ARM1176, ThreadX) | `CWE-345, CWE-306` | `9.8` | `full_system/confirmed` | [Ricoh/SP_C261SF_C260SFL__B07-24](Ricoh/SP_C261SF_C260SFL__B07-24/README.md) |
| `B11-01` | Ruijie | RG-EG2100-P (RGOS 11.9(4)B12P3, Release 08181723) | `CWE-347` | `7.2` | `user_mode/partially_confirmed` | [Ruijie/RG-EG2100-P__B11-01](Ruijie/RG-EG2100-P__B11-01/README.md) |
| `B12-22` | Sangoma | A-Series (A25) 2.10.0.6746 | `CWE-321` | `7.5` | `full_system/partially_confirmed` | [Sangoma/A-Series_A25_2.10.0.6746__B12-22](Sangoma/A-Series_A25_2.10.0.6746__B12-22/README.md) |
| `B08-10` | Schneider Electric | SpaceLYnk (HW 2.x/3.x, FW 2.6.0) | `CWE-347` | `7.2` | `full_system/confirmed` | [Schneider_Electric/SpaceLYnk_HW_2.x_3.x_FW_2.6.0__B08-10](Schneider_Electric/SpaceLYnk_HW_2.x_3.x_FW_2.6.0__B08-10/README.md) |
| `B06-27` | Seeed Studio | SenseCAP WM7628N (EU868-4G) LoRa gateway, OpenWrt 21.02.0 v1.0.0 | `CWE-347, CWE-287` | `9.8` | `full_system/confirmed` | [Seeed_Studio/SenseCAP_WM7628N_EU868-4G__B06-27](Seeed_Studio/SenseCAP_WM7628N_EU868-4G__B06-27/README.md) |
| `B11-12` | Siklu | EtherHaul 1200/1200L/1200TL | `CWE-798, CWE-912` | `8.8` | `user_mode/partially_confirmed` | [Siklu/EtherHaul_1200_1200L_1200TL__B11-12](Siklu/EtherHaul_1200_1200L_1200TL__B11-12/README.md) |
| `B09-19` | Silex | AP-703W6 E model (SX-ND-7350W6) firmware 2.2.0 | `CWE-345, CWE-1391` | `9.8` | `full_system/confirmed` | [Silex/AP-703W6_E_model__B09-19](Silex/AP-703W6_E_model__B09-19/README.md) |
| `B12-24` | Sipeed | NanoKVM (2.5.4) | `CWE-494, CWE-1392` | `7.2` | `full_system/confirmed` | [Sipeed/NanoKVM_v2.5.4__B12-24](Sipeed/NanoKVM_v2.5.4__B12-24/README.md) |
| `B15-13` | SNR | SNR-AP622-I | `CWE-494, CWE-347` | `7.5` | `full_system/partially_confirmed` | [SNR/SNR-AP622-I__B15-13](SNR/SNR-AP622-I__B15-13/README.md) |
| `B09-25` | SNR | SNR-S2990X-24FQ | `CWE-347, CWE-306` | `7.5` | `full_system/confirmed` | [SNR/SNR-S2990X-24FQ__B09-25](SNR/SNR-S2990X-24FQ__B09-25/README.md) |
| `B08-24` | Solar-Log | Solar-Log Base (1000/1200/1900/2000) | `CWE-798` | `8.1` | `full_system/confirmed` | [Solar-Log/Solar-Log_Base_1000_1200_1900_2000__B08-24](Solar-Log/Solar-Log_Base_1000_1200_1900_2000__B08-24/README.md) |
| `B10-11` | SolidRun | ClearFog AM64X SR-SOM (tisdk-base-image) | `CWE-1391, CWE-287` | `9.8` | `full_system/confirmed` | [SolidRun/ClearFog_AM64X_SR-SOM_TI_SDK_base_image__B10-11](SolidRun/ClearFog_AM64X_SR-SOM_TI_SDK_base_image__B10-11/README.md) |
| `B07-06` | Speco | IP Intercom | `CWE-306` | `9.8` | `not_feasible/not_verified` | [Speco/IP_Intercom__B07-06](Speco/IP_Intercom__B07-06/README.md) |
| `B07-05` | Speco | SPIP IP Audio Series | `CWE-347, CWE-345` | `7.2` | `user_mode/partially_confirmed` | [Speco/SPIP_IP_Audio_Series__B07-05](Speco/SPIP_IP_Audio_Series__B07-05/README.md) |
| `B04-19` | Sumavision | EMR3.0 | `CWE-306` | `8.8` | `user_mode/partially_confirmed` | [Sumavision/EMR3.0__B04-19](Sumavision/EMR3.0__B04-19/README.md) |
| `B04-20` | Sumavision | IPQAM3 QT242 | `CWE-347, CWE-306` | `9.8` | `full_system/confirmed` | [Sumavision/IPQAM3_QT242__B04-20](Sumavision/IPQAM3_QT242__B04-20/README.md) |
| `B08-23` | Supermicro | X11SPM-F (ASPEED AST2500 BMC, firmware SMT_X11AST2500_171_20.bin 1.71.20) | `CWE-347, CWE-345` | `6.4` | `full_system/confirmed` | [Supermicro/X11SPM-F_AST2500_BMC__B08-23](Supermicro/X11SPM-F_AST2500_BMC__B08-23/README.md) |
| `B07-10` | Swann | NHD-876 (v01.00.230109.1501, OEM board ANLIAN-FH8856, Fullhan FH8856, RT-Thread 2.1.0) | `CWE-347, CWE-345` | `6.8` | `user_mode/confirmed` | [Swann/NHD-876__B07-10](Swann/NHD-876__B07-10/README.md) |
| `B13-30` | Tenda | AC15 | `CWE-306, CWE-798` | `8.8` | `full_system/confirmed` | [Tenda/AC15__B13-30](Tenda/AC15__B13-30/README.md) |
| `B10-05` | Tenvis | IPRobot3 | `CWE-347, CWE-798` | `7.2` | `user_mode/confirmed` | [Tenvis/IPRobot3__B10-05](Tenvis/IPRobot3__B10-05/README.md) |
| `B10-04` | Tenvis | JPT3815W | `CWE-347, CWE-306` | `9.8` | `full_system/confirmed` | [Tenvis/JPT3815W__B10-04](Tenvis/JPT3815W__B10-04/README.md) |
| `B14-04` | Teradek | Cube | `CWE-347` | `8.8` | `user_mode/confirmed` | [Teradek/Cube__B14-04](Teradek/Cube__B14-04/README.md) |
| `B16-30` | TP-Link | Deco X50 (X50 3.0 / V3 hardware, MediaTek MT7981; firmware 1.3.0 Build 20240227 Rel. 41642) | `CWE-321` | `4.8` | `full_system/confirmed` | [TP-Link/Deco_X50_X50_3.0_V3_MT7981__B16-30](TP-Link/Deco_X50_X50_3.0_V3_MT7981__B16-30/README.md) |
| `B16-23` | TRENDnet | TEG-30102WS (image header product string: TPE-30102WS), firmware 1.00.21, HW v1.0R | `CWE-494, CWE-347` | `7.2` | `full_system/confirmed` | [TRENDnet/TEG-30102WS_image_header_product_string_TPE-30102WS__B16-23](TRENDnet/TEG-30102WS_image_header_product_string_TPE-30102WS__B16-23/README.md) |
| `B14-18` | TRENDnet | TEG-3102WS (release notes also list TPE-3102WS; hardware v1.0R; firmware 1.00.14, 02/2025; Emplus/Senao Realtek 930X build, MIPS32 BE) | `CWE-321` | `6.8` | `full_system/confirmed` | [TRENDnet/TEG-3102WS__B14-18](TRENDnet/TEG-3102WS__B14-18/README.md) |
| `B16-27` | TRENDnet | TEG-524WS | `CWE-494, CWE-345` | `7.2` | `full_system/confirmed` | [TRENDnet/TEG-524WS__B16-27](TRENDnet/TEG-524WS__B16-27/README.md) |
| `B12-27` | TRENDnet | TEG-7124WS | `CWE-494, CWE-345` | `7.2` | `full_system/confirmed` | [TRENDnet/TEG-7124WS__B12-27](TRENDnet/TEG-7124WS__B12-27/README.md) |
| `B14-17` | TRENDnet | TEW-921DAP (hardware v1.0R; firmware 2.17B02; CAMEO-built OpenWrt Chaos Calmer 15.05.1, Qualcomm IPQ60xx, AArch64/musl) | `CWE-494, CWE-295` | `7.5` | `full_system/confirmed` | [TRENDnet/TEW-921DAP__B14-17](TRENDnet/TEW-921DAP__B14-17/README.md) |
| `B10-30` | TRENDnet | TEW-929DRU | `CWE-347, CWE-319` | `7.5` | `user_mode/confirmed` | [TRENDnet/TEW-929DRU__B10-30](TRENDnet/TEW-929DRU__B10-30/README.md) |
| `B09-12` | Tripp Lite | B093 Series KVM Console (Firmware 4.12.3) | `CWE-345, CWE-347` | `8.8` | `user_mode/confirmed` | [Tripp_Lite/B093_Series_KVM_Console_Firmware_4.12.3__B09-12](Tripp_Lite/B093_Series_KVM_Console_Firmware_4.12.3__B09-12/README.md) |
| `B14-05` | TSC | MF2400 Series (mainboard MB4S, EZ command set) | `CWE-494` | `8.8` | `full_system/partially_confirmed` | [TSC/MF2400_Series_mainboard_MB4S_EZ_command_set__B14-05](TSC/MF2400_Series_mainboard_MB4S_EZ_command_set__B14-05/README.md) |
| `B16-10` | Uniview | IPC2325LBR3-SPZ28-D (IPC_D1202-B0007P72D1904C82, DIPCV100R002B02D007SP72C82) | `CWE-494, CWE-319` | `8.1` | `full_system/confirmed` | [Uniview/IPC2325LBR3-SPZ28-D__B16-10](Uniview/IPC2325LBR3-SPZ28-D__B16-10/README.md) |
| `B11-21` | Uniview | NVR302-08S-P8 (NVR301_302P_W_General-B3211.31.46.211227, NVR-B3211.31.46) | `CWE-494` | `7.1` | `full_system/partially_confirmed` | [Uniview/NVR302-08S-P8__B11-21](Uniview/NVR302-08S-P8__B11-21/README.md) |
| `B13-27` | Upvel | UR-825AC | `CWE-494, CWE-295` | `7.5` | `full_system/confirmed` | [Upvel/UR-825AC__B13-27](Upvel/UR-825AC__B13-27/README.md) |
| `B15-07` | USRobotics | USR3513 Courier 4G LTE Cat 1 Cellular Gateway (firmware 0153, Intel Quark X1000 / Yocto) | `CWE-494, CWE-1392` | `8.8` | `full_system/confirmed` | [USRobotics/USR3513_Courier_4G_LTE_Cat_1_Cellular_Gateway_FW_0153_Intel___B15-07](USRobotics/USR3513_Courier_4G_LTE_Cat_1_Cellular_Gateway_FW_0153_Intel___B15-07/README.md) |
| `B02-08` | Victron | Cerbo GX (Venus OS v2.94) | `CWE-347, CWE-345` | `6.8` | `full_system/confirmed` | [Victron/Cerbo_GX_Venus_OS_v2.94__B02-08](Victron/Cerbo_GX_Venus_OS_v2.94__B02-08/README.md) |
| `B09-03` | WatchGuard | Dimension 2.3.2 | `CWE-347, CWE-345` | `7.2` | `full_system/confirmed` | [WatchGuard/Dimension_2.3.2__B09-03](WatchGuard/Dimension_2.3.2__B09-03/README.md) |
| `B10-10` | Westermo | WeOS 5.8.2 (package images: Coronet, Dagger; release also lists Redfox/Lynx/Viper/Wolverine) | `CWE-347, CWE-295` | `7.5` | `full_system/confirmed` | [Westermo/WeOS_5.8.2_Redfox_Lynx_Viper_Wolverine__B10-10](Westermo/WeOS_5.8.2_Redfox_Lynx_Viper_Wolverine__B10-10/README.md) |
| `B12-30` | WTI | AFS v3.03 (wti3352_afs, ARM) | `CWE-494, CWE-295` | `7.5` | `full_system/confirmed` | [WTI/AFS_v3.03_wti3352_afs_ARM__B12-30](WTI/AFS_v3.03_wti3352_afs_ARM__B12-30/README.md) |
| `B09-01` | WTI | Console Server (TSM) v8.13 | `CWE-347, CWE-295` | `8.1` | `full_system/confirmed` | [WTI/Console_Server_TSM_v8.13__B09-01](WTI/Console_Server_TSM_v8.13__B09-01/README.md) |
| `B09-02` | WTI | Switched PDU (VMR) v4.08 | `CWE-347, CWE-22` | `7.2` | `full_system/confirmed` | [WTI/Switched_PDU_VMR_v4.08__B09-02](WTI/Switched_PDU_VMR_v4.08__B09-02/README.md) |
| `B10-03` | Xerox | Xerox D136 Copier/Printer (software 35.02.21, Controller ROM 1.200.15; Fuji Xerox 'WengeXC' platform, VxWorks 6.3 on 32-bit big-endian PowerPC, no Linux rootfs) | `CWE-347, CWE-494` | `7.2` | `user_mode/partially_confirmed` | [Xerox/Xerox_D136_Copier_Printer__B10-03](Xerox/Xerox_D136_Copier_Printer__B10-03/README.md) |
| `B16-11` | XtendLan | NVR-801J (Xiongmai OEM, hardware MBD6304T) | `CWE-494, CWE-345` | `8.0` | `full_system/partially_confirmed` | [XtendLan/NVR-801J__B16-11](XtendLan/NVR-801J__B16-11/README.md) |
| `B05-27` | Yamaha | SWX2210-8G (Rev.1.02.14, build Feb  7 2025 14:45:31; Nucleus PLUS RTOS on Realtek RTL8380 MIPS32 big-endian) | `CWE-347, CWE-494` | `7.5` | `user_mode/partially_confirmed` | [Yamaha/SWX2210-8G__B05-27](Yamaha/SWX2210-8G__B05-27/README.md) |
| `B03-20` | Yeastar | TA410/TA810 (FXO VoIP gateway, firmware 41.19.12.23) | `CWE-321, CWE-347` | `7.5` | `user_mode/partially_confirmed` | [Yeastar/TA410_TA810__B03-20](Yeastar/TA410_TA810__B03-20/README.md) |
| `B03-08` | Zyxel | GS1900-10HP (firmware V2.90(AAZI.4)C0, model code AAZI; Realtek switch SDK, Linux 2.6.19, MIPS32 big-endian, uClibc 0.9.28) | `CWE-347, CWE-354` | `7.2` | `user_mode/confirmed` | [Zyxel/GS1900-10HP__B03-08](Zyxel/GS1900-10HP__B03-08/README.md) |

## `partially_confirmed` (11)

| ID | Vendor | Product | CWE | CVSS 3.1 | Emulation | Report |
|---|---|---|---|---|---|---|
| `B02-09` | BAS-IP | AV-02D | `CWE-347, CWE-798` | `7.1` | `full_system/partially_confirmed` | [BAS-IP/AV-02D__B02-09](BAS-IP/AV-02D__B02-09/README.md) |
| `B15-25` | BDCOM | S2900-48P6X 2.2.0F build 103119 (model token matrix-220F_3954_interAptiv; VxWorks 6.5, MIPS32 big-endian, monolithic image) | `CWE-494, CWE-345` | `6.8` | `user_mode/partially_confirmed` | [BDCOM/S2900-48P6X__B15-25](BDCOM/S2900-48P6X__B15-25/README.md) |
| `B08-18` | Dinstar | DAG1000-4/8S | `CWE-347` | `7.2` | `full_system/partially_confirmed` | [Dinstar/DAG1000-4_8S__B08-18](Dinstar/DAG1000-4_8S__B08-18/README.md) |
| `B15-17` | Fanvil | X4U Pro | `CWE-494` | `7.2` | `full_system/partially_confirmed` | [Fanvil/X4U_Pro__B15-17](Fanvil/X4U_Pro__B15-17/README.md) |
| `B15-01` | Fermax | Marine SIP Panel 3919 (firmware 2.12.44.5.8; Fanvil OEM platform, SigmaStar SSD20x, ARMv7 hard-float uClibc) | `CWE-494, CWE-306` | `8.1` | `full_system/partially_confirmed` | [Fermax/Marine_SIP_Panel_FW_2.12.44.5.8_Fanvil_OEM_platform_SigmaSta__B15-01](Fermax/Marine_SIP_Panel_FW_2.12.44.5.8_Fanvil_OEM_platform_SigmaSta__B15-01/README.md) |
| `B07-01` | KEBA | KeContact P30 (a-/b-/c-/e-series) | `CWE-306` | `4.3` | `user_mode/partially_confirmed` | [KEBA/KeContact_P30_a-_b-_c-_e-series__B07-01](KEBA/KeContact_P30_a-_b-_c-_e-series__B07-01/README.md) |
| `B14-22` | LevelOne | WAB-5010 | `CWE-798, CWE-306` | `5.4` | `full_system/partially_confirmed` | [LevelOne/WAB-5010__B14-22](LevelOne/WAB-5010__B14-22/README.md) |
| `B10-12` | Samsung | BD-H5900 Blu-ray Disc Player (B-HM60BSPWWB-1016.3, MTK MT8560) | `CWE-347, CWE-345` | `6.6` | `user_mode/partially_confirmed` | [Samsung/BD-H5900_Blu-ray_Disc_Player__B10-12](Samsung/BD-H5900_Blu-ray_Disc_Player__B10-12/README.md) |
| `B16-29` | SNR | SNR-VG-2000-16S | `CWE-494` | `7.2` | `full_system/partially_confirmed` | [SNR/SNR-VG-2000-16S__B16-29](SNR/SNR-VG-2000-16S__B16-29/README.md) |
| `B15-02` | TerraMaster | F2-210 (TOS 4.2.44 Update Package, ARM realtek1296) | `CWE-494, CWE-347` | `7.2` | `full_system/partially_confirmed` | [TerraMaster/F2-210_TOS_4.2.44_Update_Package_ARM_realtek1296__B15-02](TerraMaster/F2-210_TOS_4.2.44_Update_Package_ARM_realtek1296__B15-02/README.md) |
| `B05-26` | Yamaha | RTX830 (Rev.15.02.33, build Tue Jul 15 12:21:51 2025; Enea OSE on ARMv7-A Cortex-A9 x2, Marvell Armada 385) | `CWE-347, CWE-494` | `7.5` | `full_system/partially_confirmed` | [Yamaha/RTX830__B05-26](Yamaha/RTX830__B05-26/README.md) |

## `needs_review` (8)

| ID | Vendor | Product | CWE | CVSS 3.1 | Emulation | Report |
|---|---|---|---|---|---|---|
| `B07-13` | BrightSign | BOS 8.2.75 (impala platform) | `CWE-347, CWE-345` | `7.0` | `full_system/partially_confirmed` | [BrightSign/BOS_8.2.75_impala_platform__B07-13](BrightSign/BOS_8.2.75_impala_platform__B07-13/README.md) |
| `B10-09` | Conceptronic | C8XVR (Hikvision OEM NVR, Hi3521A) V3.4.88 build 20180801 | `CWE-347, CWE-321` | `6.6` | `full_system/partially_confirmed` | [Conceptronic/C8XVR__B10-09](Conceptronic/C8XVR__B10-09/README.md) |
| `B14-01` | Htek | UC926S | `CWE-494, CWE-306` | `8.8` | `full_system/not_verified` | [Htek/UC926S__B14-01](Htek/UC926S__B14-01/README.md) |
| `B05-10` | HW group | PoSDAM2 (Poseidon2 family) firmware 3.9.1 build 7215, ColdFire V2 bare-metal | `CWE-347, CWE-494` | `7.2` | `user_mode/partially_confirmed` | [HW_group/PoSDAM2__B05-10](HW_group/PoSDAM2__B05-10/README.md) |
| `B04-27` | JetKVM | JetKVM v1 (RV1106) | `CWE-347, CWE-345` | `6.8` | `full_system/partially_confirmed` | [JetKVM/JetKVM_v1_RV1106__B04-27](JetKVM/JetKVM_v1_RV1106__B04-27/README.md) |
| `B14-14` | LANCOM | LC-GS-3528X | `CWE-327, CWE-347` | `n/a` | `user_mode/partially_confirmed` | [LANCOM/LC-GS-3528X__B14-14](LANCOM/LC-GS-3528X__B14-14/README.md) |
| `B13-02` | Raritan | Dominion PX | `CWE-1392` | `n/a` | `full_system/partially_confirmed` | [Raritan/Dominion_PX__B13-02](Raritan/Dominion_PX__B13-02/README.md) |
| `B14-29` | SNR | SNR-S4350X | `CWE-306, CWE-258` | `6.8` | `full_system/confirmed` | [SNR/SNR-S4350X__B14-29](SNR/SNR-S4350X__B14-29/README.md) |

## `not_cve` (4)

| ID | Vendor | Product | CWE | CVSS 3.1 | Emulation | Report |
|---|---|---|---|---|---|---|
| `B01-09` | AVM | FRITZ!Box 7530 (FRITZ!OS 08.26, HW236) | `CWE-347, CWE-328` | `n/a` | `full_system/partially_confirmed` | [AVM/FRITZ_Box_7530__B01-09](AVM/FRITZ_Box_7530__B01-09/README.md) |
| `B03-11` | Keenetic | KN-1012 | `CWE-347` | `n/a` | `not_feasible/not_verified` | [Keenetic/KN-1012__B03-11](Keenetic/KN-1012__B03-11/README.md) |
| `B03-09` | MikroTik | RouterOS 7.17.2 (ARM64) | `CWE-347` | `n/a` | `not_feasible/not_verified` | [MikroTik/RouterOS_7.17.2_ARM64__B03-09](MikroTik/RouterOS_7.17.2_ARM64__B03-09/README.md) |
| `B02-15` | Synology | RT6600ax (SRM 1.3.2-9366-3) | `CWE-347` | `n/a` | `full_system/not_verified` | [Synology/RT6600ax_SRM_1.3.2-9366-3__B02-15](Synology/RT6600ax_SRM_1.3.2-9366-3__B02-15/README.md) |
