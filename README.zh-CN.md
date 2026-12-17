# Open Camera Color Studio

[English](README.md) | **简体中文** · [物理胶片配方对照指南 (`LUT ↔ 红晕 ↔ 颗粒`)](docs/film-stock-pairing-guide.zh-CN.md) · [商业摄影例外许可 (`EXCEPTIONS.md`)](EXCEPTIONS.md) · [更新日志 (`v3.5.0`)](CHANGELOG.md) · [配套 Z8 固件分支 (`fenestra-z8`)](https://github.com/SweetSourFox/fenestra-z8)

[![License: CC BY-NC-SA 4.0 + EXCEPTIONS.md](https://img.shields.io/badge/License-CC_BY--NC--SA_4.0_%2B_EXCEPTIONS.md-blue.svg)](LICENSE)
[![Release](https://img.shields.io/badge/Release-v3.5.0-brightgreen.svg)](CHANGELOG.md)
[![Spectral Film V5](https://img.shields.io/badge/Spectral_Film_V5-去色彩断层_%2B_直出原片负片-orange.svg)](presets/spectral-film-v5/)
[![Halation V6](https://img.shields.io/badge/Z8_Halation_V6.7-5.38倍静图_%2B_高ISO加速_%2B_Z8真机全通-red.svg)](z8-firmware/halation-v6/)
[![Grain V2](https://img.shields.io/badge/Z8_Film_Grain_V2-暗部加权11.5倍物理颗粒-blue.svg)](z8-firmware/film-grain-v2/)
[![Stock Nikon EXPEED 7](https://img.shields.io/badge/Nikon_.NP3_(0310)-原厂固件免改直用-purple.svg)](presets/spectral-film-v5/presets/)

**`CC BY-NC-SA 4.0` + [`EXCEPTIONS.md`](EXCEPTIONS.md)（商业摄影与调色明确豁免）· 跨品牌相机 3D LUT 色彩校准器 · 通用尼康灵活优化校准 `.NP3` (`0310`) 工作台 · V5 抗色彩断层胶片与直出原片套件（17 预设）· Halation V6.7 双版光晕引擎（`z8_halation_v6.h`，ARM64 NEON + 2/3 核 SMP，Z8 真机验证通过）· 暗部加权物理负片颗粒内核（`z8_film_grain_v2.h`）**

> **真机验证说明（`physical_camera_verified = true`）**：配套 Z8 固件集成（[`SweetSourFox/fenestra-z8`](https://github.com/SweetSourFox/fenestra-z8) `v71.7-r31-halation-v6.7`，生产版 `Build ID 0x99196148` / HIL 测试包 `0xa53add0d`）已在**物理尼康 Z8 真机完成全量 HIL 实测签收**（连续运行 58+ 分钟 `0` 看门狗重启、`selftest-ro` `9/9 PASS`、`v67-stabperf-gate` `10/10 PASS`、累计 9 次 45.7 MP RAW+JPEG 连拍 `quarantine_cnt = 0` 且 `smp_helpers_online = 2`、连拍后双核红晕 L2+LUT+颗粒 AF 烤机 `8/8 PASS`），同时通过全部 6 道 `qemu-aarch64` / Unicorn / `z8-qemu` 自动化门禁。
>
> **原厂固件零修改直用**：直接把任意 `.NP3`（`0310`）文件复制进存储卡 `NIKON/CUSTOMPC/` 目录，即可用于**尼康 EXPEED 7 原厂固件机身**（`Z6III`、`Z8 C3.00+`、`Z9 C5.10+`、`Zf C2.00+`、`Z50II`、`Z5II`、`ZR`）及 **Nikon NX Studio 1.7.0+**；也可将任意 `33³ .cube` 3D LUT 导入达芬奇、Lightroom、Capture One 等工具。*（若往 Z8 扩展存储卡复制 `.cube`，请保持文件名主干 `<= 26` 字符并通过 [`z8-firmware/tools/verify_z8_card.py`](z8-firmware/tools/verify_z8_card.py) 校验卡结构。）*

---

## 可视化效果实拍与物理验证展示（`v3.5.0`）

### 00. V6.7 StabPerf + V6.6 物理重标定（`v3.5.0`）重大升级：45.7 MP 静图 `5.38×` 零损加速、高 ISO 实时预览提速与物理 Z8 真机 HIL 全通签收

0. **明确区分并同时提供两版 CS800T 光晕模式（`z8-firmware/halation-v6/z8_halation_v6.h`）**：
   - **CS800T 写实直出版（Strict Photoreal，`profile=0`，固件 `style=3` 菜单项 `"红晕·写实"` / `"Halation Real"`）**：围绕 P0 连续 HDR 物理真值模型（[`p0_halation_physics_oracle.py`](z8-firmware/halation-v6/p0_halation_physics_oracle.py)）标定，采用四尺度各向同性高斯基（`{76, 108, 48, 24}`）+ 非负菲涅尔全反射（TIR）亮环 + 局部反差限流器 + 曝光域 H&D 负片特性叠加（4K 点光源实测 `r50 = 1.64%W`、`r10 = 3.40%W`、`r06 = 3.74%W`、`6%W = 1.0 ADU`）；*台南夜市* 钴蓝招牌红偏均值由 `61.81 → 36.02 ADU` 显著收敛，同时 `6000K` 白灯 `r70` 呈自然绯红晕（`r70 R-B = +13.5 ADU`）。
   - **CS800T 电影氛围远尾版（Cinematic Aura，`profile=2`，固件 `style=4` 菜单项 `"红晕·电影"` / `"Halation Aura"`）**：单调指数衰减四尺度远尾权重（`{56, 88, 68, 44}`，静图 `r2/r3 = 3/3`；`4K 点光源 r50 = 1.78%W`、`r10 = 3.69%W`、`r06 = 6.15%W`、`6%W = 4.00 ADU`；台南 `r70 R-B = +16.0 ADU`），消除平层红雾（`veggie` 夜空均值降至 `1.626 ADU`），针对夜景霓虹与橱窗提供更饱满柔和的氛围拖尾（`veggie` 橱窗灯牌 `max_dR`: `33.0 → 45.0 ADU`），同时保持平坦墙体 `0.00 ADU` 零误触、纯蓝条 `ring_dR = 0.0`。
   - **Harman Phoenix II 琥珀暖晕（`profile=1`）** 完整保留；**P3 传统 C-41 微光晕** 按规划暂缓至后续周期实现。
1. **V6.1 $C^\infty$ 连续防硬边 DIR + V6.2 实时取景极速路径（较 V6.1 再提速 `3.31×–3.52×`）**：
   - 彻底移除 V6.0 中导致路面/墙体/夜空“饼干模具”锐利硬边的二值开关截止（`add_r > 2*amb_r`、`dh_r > 256`）、`ex_r < 32` 截断、`<< 2` 四级阶跃量化以及正向叠加抖动下溢：改用有理二次零斜率起步的纯乘法 DIR（`dh2 / (dh2 + 1200)`）与噪声基底正则化 `veil_w`，`radial_continuity` 达 `dark_night (3.5, 1.75, 2.0)` 写实 / `(3.25, 2.0, 2.0)` 电影、`blue_wall (3.5, 1.5, 2.5)` / `(3.25, 1.5, 3.25)`。
   - 全定点整数 NEON（`z8_halation_v6_kernels.h`：0 条浮点运算指令、经 `HZ6_COLD_PA` 达成全 ELF 0 处 Q 寄存器溢出含 `stur`/`ldur` 与 `[x29]`、0 `.data`/`.bss`、`500,336 B` 工作区零增长、`bayer_val * 8` 零 UB、`__asm__ volatile` `ld1` 通过 `clang-21 -Os` 与 `aarch64-gcc -O2` 60/60 双编译器 0-diff 验证）：
     - **V6.6 三档物理重标定 + V6.7 45.7 MP 静图 NV16 极速路径（11/11 静图黄金平面逐比特 `100% 0-diff`，`qemu-aarch64` TCG）**：3 核 JPEG SMP + Stage 1 暗块剪枝与单像素 RGB 备忘 + Stage 2 NEON `hz6_mix_2scale_g_row_v6` + Stage 3 8-wide NEON `dark + dir`（青蓝暗部 `B > G` 与 `B > R + 60` 双重门控 `veil_tab`）与中灰线性区向量化，将 *Veggie Galaxy* `8256×5504` 写实压至 **`893.78 ms`（较 V6.1 `5.38×`，单核 `2321.09 ms`）**、电影压至 **`1008.44 ms`（较 V6.1 `5.58×`，单核 `2728.67 ms`）**、*台南夜市* `8232×5490` 压至 **`872.38 ms`（单核 `2320.28 ms`）**。
     - **`1024×682` LCD NV12（`qemu-aarch64` 纯 TCG 耗时）**：编译期 `1.6 KiB` `g_v6_lv_dhu_dark`（`0.00 ms` `S3prep`）+ 高 ISO `y_span <= 56` 平滑放宽 + 奇数高尾行保护，写实降至 **`26.40 ms`（较 V6.1 `4.01×`）**、电影降至 **`24.63 ms`（较 V6.1 `5.00×`）**（ISO 12800 含噪实拍提速 **`32%–42%`**，`PSNR 55.5–57.5 dB`）。
     - **`1280×856` EVF NV12（`qemu-aarch64` 纯 TCG 耗时）**：偶数步长 **`b = 6`**（`214×143`，网格减少 30%，零跨格拆块/零奇数行回退）将写实降至 **`32.21 ms`（较 V6.1 `5.30×`）**、电影降至 **`37.87 ms`（较 V6.1 `5.10×`）**（`PSNR 51.3–53.0 dB`）。
   - **物理尼康 Z8 真机 HIL 签收 + 全系统 `z8-qemu` 遥测（`physical_camera_verified = true`，[`z8_qemu_v6_live_telemetry.json`](z8-firmware/halation-v6/z8_qemu_v6_live_telemetry.json)）**：已在配套 V6.7 StabPerf 固件 `5a494ad3...`（生产 `Build ID 0x99196148` / HIL `0xa53add0d`，[`fenestra-z8`](https://github.com/SweetSourFox/fenestra-z8)）上完成物理 Z8 真机连续 58+ 分钟 `0` 重启、`selftest-ro` `9/9 PASS`、`v67-stabperf-gate` `10/10 PASS`、9 次 45.7 MP RAW+JPEG 连拍 `quarantine_cnt = 0` & `smp_helpers_online = 2` 以及全套 6 项仿真门禁（45,705,600 点 14-bit NEF Bayer `0-diff`）。
   - **新增存储卡与固件一致性工具**：离线拍摄卡检验脚本 [`verify_z8_card.py`](z8-firmware/tools/verify_z8_card.py) 与 81.8 MB 全镜字节归因审计脚本 [`audit_z8_full_attribution.py`](z8-firmware/tools/audit_z8_full_attribution.py)。

| P0 连续 HDR 物理真值仿真参照（`p0_halation_physics_oracle.py`） |
| :---: |
| ![V6 P0 连续 HDR 物理真值模型](docs/images/v7-p0-hdr-oracle-reference.jpg) |
| **45.7 MP ARM64 SOOC 对照：V5.2 vs V6 `写实直出版 (Strict Photoreal)` vs V6 `电影氛围远尾版 (Cinematic Aura)`** |
| ![V6 45.7MP 写实 vs 电影 vs V5.2 对照](docs/images/v7-halation-v6-strict-vs-aura-vs-v52-45mp.jpg) |
| **全系统 `z8-qemu`（QEMU 11.1.1）+ 物理尼康 Z8 真机 HIL 全通签收（`z8_unk=0`，`panics=0`，`physical_camera_verified=true`）** |
| ![z8-qemu V6 双模式实时取景验证图](docs/images/v7-z8-qemu-live-v6-compare.jpg) |

### 物理胶片直出配方速查表（LUT ↔ 红晕 ↔ 颗粒）

完整对照表（含全部 V5 预设 + 富士/黑白 19 组日常卡 LUT + `XM6` vs `仅 ARM` NegGrain V2 说明及 HDR/HEIF 兼容表）见 [`docs/film-stock-pairing-guide.zh-CN.md`](docs/film-stock-pairing-guide.zh-CN.md)：

| 胶片类别 / `.cube` 预设 | 推荐光学柔焦 (`HDF 风格` + 强度) | 推荐颗粒 (`强度 / 尺寸 / 锐度`) | 物理依据简述 |
| :--- | :--- | :---: | :--- |
| **CineStill 800T 夜景** (`CS800T_Night_*_33.cube`) | **`红晕·写实`** + **`中`** *(氛围拖尾可用 **`红晕·电影`**)* | **`3–4` / `中` / `清晰`** | 剥离 Remjet 层产生真实绯红背向散射；选 `仅 ARM` 可启用 `11.5×` 暗部加权 NegGrain V2。 |
| **CineStill 800T 日光** (`CS800T_Day_*_33.cube`) | **`红晕·写实`** + **`弱`** | **`3` / `中` / `清晰`** | 抑制亮天空大面积泛红，保留日光逆光锐利边缘晕光。 |
| **Harman Phoenix II 200** (`Harman_Phoenix_II_V5_33.cube`) | **`红晕·写实`** + **`弱`** (日光) / **`中`** (夜景) | **`4–5` / `中` 或 `大` / `清晰`** | 透明片基无防光晕染料层，晶体颗粒感较粗。 |
| **Kodak Vision3 500T / 250D** & **Fuji Eterna** | **`关闭`** *(仅模拟镜头滤镜时可选 `黑柔` `弱`)* | **`2–3` / `小–中` / `清晰`** | **自带碳黑 Remjet 层吸收杂散光，真实底片绝无红晕。** |
| **Kodak Portra 400 / Gold 200 / Fuji Pro 400H** | **`关闭`** | **`1–3` / `小` (`Gold`: `小–中`) / `清晰`** | 具备高效 C-41 防光晕层；Portra 400 为超细颗粒（`1–2 / 小`）。 |
| **ORWO Wolfen NC500** (`ORWO_NC500_V5_33.cube`) | **`关闭`** | **`4` / `中` / `清晰`** | 带有染料防光晕层，呈复古电影乳剂粗颗粒质感。 |
| **富士反转正片 & ACROS 100 黑白** | **`关闭`** | **`关闭–2` / `小` / `清晰`** | E-6 反转片与超微粒黑白无彩色红晕、粒子极细腻。 |

---

### 0. V6.2 / `v3.2.4` 核心升级：修正 Kodak 2383 官方 LAD 暗部死黑、紧焦红晕 V5.2 与 `z8-qemu` 全系统真机仿真

0. **Kodak `2383` 正片印片暗部死黑根因修复（`v3.2.4`，[`presets/spectral-film-v5/spectral_film_engine_v5.py`](presets/spectral-film-v5/spectral_film_engine_v5.py)）**：
   - **问题根因**：此前 `KODAK_2383_PRINT_AIM = [1.56, 1.52, 1.48]` 比柯达 `H-1-2383t` 官方中灰目标密度 **`LAD = [1.09, 1.06, 1.03]`** 暗了约 `1.6 EV`，且把显示域输入当作高动态场景光叠乘了 `surround_gamma_comp = 1.74–1.78` 并缺少放映机眩光托底，导致 `sRGB 0.00–0.20` 整段暗部塌进 `ADU 10–15`（台南建筑立面均值仅 `11.8 ADU`）。
   - **官方 `LAD = [1.09, 1.06, 1.03]` + `0.35%` 银幕放映眩光重校准**：恢复真实 35mm 影院级阶调（`sRGB 0.20 -> 0.184–0.225`，对比修复前 `0.059–0.118`；*台南夜市* 暗部立面 `11.8 -> 28.1 ADU` 提升 `2.38×`；*Veggie Galaxy* 砖墙与树叶 `61.7 -> 73.4 ADU`），同时比通透的 `DirectNeg` 直出负片（`0.254–0.346`）仍保持更沉稳的正片戏剧反差（差值 `1.37×–1.59×`）。
   - **全部 17 组预设重建通过验证**：所有重编译后的 `33³ .cube` 与 OKLab `.NP3 (0310)` 均严格满足嵌入式 `cube.c`、`<= 4.8 ADU/step` 零反转平滑度，以及全部 `36/36` `pytest` 用例。

| Kodak `2383` 官方 `LAD=[1.09, 1.06, 1.03]` 修复前后 45.7 MP ARM64 SOOC 对照（旧版 `LAD=1.56` vs 修复 `LAD=1.09` vs `DirectNeg`） |
| :---: |
| ![Kodak 2383 官方 LAD 修复 45.7 MP 实拍对比](docs/images/v6-2383-lad-fix-compare.jpg) |

1. **V5.2 真实 35mm CineStill 800T 实拍 PSF 标定与克制中性光雾 DIR（`z8-firmware/halation-v5/z8_halation_v5.h`）**：
   - **彻底解决 V5.1 过宽泛红雾与墙体/树冠过曝串色**：实测多组真实 CineStill 800T 实拍负片后，发现真胶片光晕半高宽集中在 **`0.65%W – 1.85%W`**，至 **`2.8% – 4.1%W`** 已衰减 90% 并迅速归零（V5.1 偏大 `3×`）。V5.2 将三尺度光学金字塔收紧为 `r1=1U, r2=2U, r3=2U`（`wr_p0 = {124, 108, 24}`），提高第 3 区超白起始点至 `knee_sup_r = 53000U`（约 `sRGB 234`），并将冷白眩光 DIR 抑制温柔收敛至 `dir_b_q8 <= 136/256`、`dir_g_q8 = 39% * dir_b`，使红晕干脆利落、丝滑收敛。
   - **实测拟合数据（4K 仿真 + 45.7 MP SOOC）**：4K 暖色点光源（`r=1.75%W`）实测 **`peak = 131.0 ADU`、`50% @ 0.90%W`、`10% @ 2.70%W`、`6%W 远场归零 0.00 ADU`**；4K 逆光刀锋边 `50% @ 0.75%W`；`8×8` 微点光源保持 `57.0 ADU`；`veggie_galaxy` 四处光源紧密克制在 `+125 / +128 / +157 / +139 ADU`（`5_ref_red_neon = +85 ADU`）；台南冷白路灯 `(5116,1588)` 在 `r=70 px` 呈现自然绯红晕（`HalV5.2 R-B = +10.0 ADU`，成片 `+15.5 ADU`），钴蓝招牌 `B_shift = +0.18 ADU`；平滑灰阶 `max_step = 1.0 ADU`（零反转），`flat sRGB 180 = [0.0, 0.0, 0.0] ADU`。

2. **V2 暗部加权物理彩色负片颗粒（`z8-firmware/film-grain-v2/z8_film_grain_v2.h`）**：
   - **纠正原厂颗粒亮部过噪的物理反常**：真实彩色负片由于暗部密度薄、扫描/印片需要高增益提亮，颗粒在**暗部显著**、而在染料高度融合的**高光区细腻平滑**；原厂 `ZFG1` 线性颗粒反而在 `Y=170..220` 亮部注入约 `6.8 ADU` 噪点。
   - **实测亮度曲线（`str=4, sz=2`）**：暗部（`Y=20–65`）均值 `5.88 ADU` vs 亮部（`Y=170–240`）仅 **`0.51 ADU`**（**暗/亮颗粒比高达 `11.49×`**），并具备质数 `83×83` 分块哈希抗平铺与暗部专属微弱 CMY 染料色噪（`Y < 160`）。

| `veggie_galaxy` 整图实拍对比：V5（`HalV4 + 原厂 ZFG1 颗粒`）vs V6.2（`HalV5.2 真实胶片紧焦 PSF + 暗部加权颗粒 V2`） |
| :---: |
| ![V6 veggie_galaxy 全景前后对比](docs/images/v6-veggie-galaxy-fullframe-compare.jpg) |
| **VeggieGalaxy 四大光源 + 台南圈出冷白街灯 + 钴蓝招牌纯蓝保护 1:1 局部放大验证** |
| ![Halation V5.2 光源 1:1 放大对比](docs/images/v6-four-circled-lights-halation-proof.jpg) |
| **负片颗粒亮度分布曲线对比 & 1:1 暗部砖墙 vs 亮部水泥护栏颗粒洁净度对照（`11.49×` 暗/亮比）** |
| ![NegGrain V2 暗部与亮部颗粒对比](docs/images/v6-shadow-weighted-grain-v2-proof.jpg) |
| **全系统 `z8-qemu`（QEMU 11.1.1，固件 Build `0x4f732c06`）四场景实时取景整机验证（`z8_unk=0`，`panics=0`，[`z8_qemu_v52_live_telemetry.json`](z8-firmware/halation-v5/z8_qemu_v52_live_telemetry.json)）** |
| ![z8-qemu V5.2 实时取景四场景对照](docs/images/v6-z8-qemu-live-v52-compare.jpg) |

- **全系统 `z8-qemu` 实时取景真机仿真遥测（`physical_camera_verified = false`）**：已在配套衍生固件仓库 [`SweetSourFox/fenestra-z8`（`v71.7-r31-halation-v5.2`）](https://github.com/SweetSourFox/fenestra-z8/releases/tag/v71.7-r31-halation-v5.2) 中完成 4 组使用修复后 `LAD=1.09` 2383 与 DirectNeg LUT 的完整整机实时取景会话验证（`veggie_v62_hal_off` `18/16`、`veggie_v62_hal_v52` `4/3` 且实时 `max_dR = +196.0 ADU`、`p995_dR = +51.0 ADU`、深空 `mean_abs_dR = 3.51 ADU`、`tainan_v62_hal_v52` `3/3` 且钴蓝灯无偏红、`veggie_v62_2383_hal_v52` `4/3` 砖墙与树叶暗部阴影彻底恢复，四组均实现 `z8_unknown_io_count = 0`、`panics = 0`、`err_nz = false`），同时 ARM64 vs Host 达成 `Y=True, UV=True` 逐像素 0 误差、`1024×682` 单帧耗时 `0.221 s`。

---

### 0A. V5 (`v3.1.0`) 核心更新：彻底消除色彩断层、连续非过曝红晕 V4 与直出版原片预设（`presets/spectral-film-v5/`）

1. **色彩断层（Color Banding）三层物理根因定位与消除（`presets/spectral-film-v5/`）**：
   - **修复 Kodak `2383` 超色域负值 `x^0.26` 导数奇点**：V4 将投射到 sRGB 色域外的负值线性分量（`lin_raw < 0`）直接硬截断在 `1e-12`，再送入 `(.)^(1/1.74)` 与 `linear_to_srgb` 幂函数，导致斜率在零点处发散（高饱和天空/霓虹出现 `9.17–23.43 ADU` 断层阶跃）。V5 引入 C-infinity `log-sum-exp` 线性色域柔性压缩与正下限（`margin=0.018, soft_floor=0.0055`），使 `blue_to_white_sky` 从 **`23.43 → 2.54 ADU`**（降低 `9.2×`）、`pure_blue` 从 **`22.02 → 0.95 ADU`**（`23.1×`）、`neon_red_to_blk_sat` 从 **`7.75 → 0.47 ADU`**（`16.3×`）。
   - **修复暗部高饱和 Jakob–Hanika 同色异谱跳变**：在 `upsample_srgb_to_spectrum()` 中加入暗部自适应 Tikhonov 正则项（`reg_vec = 2e-6 * exp(-y_init / 0.025) + 1e-8`），消除深暗纯红的红外长波端数值振荡（`Vision3_250D_DirectNeg` `red_neon`: `6.59 → 1.91 ADU`）。
   - **ARM64 4:2:2 NV16 固件实际表现**：在 `qemu-aarch64` 调用原厂 `jpeg_cube_row_neon` 4:2:2 定点链路时，`blue_to_white_sky` 最大阶跃从 **`25.00 ADU`（V4+HalV3）降至 `13.00 ADU`（`V5 2383`），并在 `CS800T DirectNeg` 与 `Kodak Gold 200` 上降至 `4.00 ADU`**；光滑灰阶宏反转归零（`shadow_inversions_lt_m25 = 0`）。

2. **连续非过曝光学红晕 V4（`z8-firmware/halation-v4/z8_halation_v4.h`）**：
   - **消除 V3 暗部 LUT 反转**：以严格单调 256 项 BT.601 sRGB-to-Linear Q16 查找表 + 增量式 YCbCr（ΔY/ΔCb/ΔCr）输出 + **4×4 Bayer sub-LSB 有序抖动**替代 V3 分段 LUT 近似（`gray max_step_adu`: `10.0 → 3.0 ADU`，`shadow_inversions`: `1 → 0`）。
   - **未过曝高亮区连续触发（`sRGB ~130–255`）**：在保留极亮过曝高光二次散射的同时，新增线性光第一区连续散射项（白灯边缘实测：**`sRGB 150` `+7.45 ADU`、`sRGB 175` `+10.67 ADU`、`sRGB 200` `+13.89 ADU`、`sRGB 225` `+20.48 ADU`、`sRGB 255` `+38.45 ADU`**；V3 在 `150/175/200` 处全为 `0.00 ADU`）；同时通过 **100% 局部平坦背景自减** 将大面积均匀 `sRGB 180` 亮面偏色彻底抑制为 **`[0.0, 0.0, 0.0] ADU`**，并保持 `100%` 纯蓝抑制。

3. **新增直出版原始胶片负片风格套件（`presets-direct-negative/`, 共 5 套预设）**：
   - 绕过 Kodak `2383` 剧场正片印片的高反差，基于中性窄带 RGB LED 扫描反演直出原片负片宽容度（覆盖 `CS800T Night/Day`、`Vision3 500T 5219 Night/Day`、`Vision3 250D 5207`），`sRGB 0.20` 暗部亮度达 **`0.254–0.346`**（相比 `v3.2.4` 修正后的 `2383` `0.184–0.225` 仍更开放 **`1.37×–1.59×`** 暗部层次）。

| V4+HalV3 vs V5+HalV4 抗断层验证对比（ARM64 NV16 光滑梯度 + 45.7 MP 实拍逆光亭台实测局部） |
| :---: |
| ![V5 抗断层验证图](docs/images/v5-banding-elimination-proof.jpg) |
| **Halation V4 连续非过曝曝光阶梯（`sRGB 150..255`）、`[0.0, 0.0, 0.0]` 平坦场零偏色控制与 45.7 MP 实拍细节** |
| ![Halation V4 曝光阶梯对比图](docs/images/v5-halation-v4-exposure-ladder.jpg) |
| **Kodak `2383` 印片风 vs 直出原始负片（`presets-direct-negative/`，45.7 MP ARM64 SOOC）** |
| ![2383 印片 vs 直出原片对比图](docs/images/v5-2383-vs-direct-negative.jpg) |
| **45.7 MP 实拍夜景/日光原片局部展示与 `z8-qemu` 双方案实时取景模拟截图** |
| ![V5 45.7MP 实拍与 z8-qemu 实时取景对比](docs/images/v5-real-45mp-sooc-showcase.jpg) |

---

### 0B. V4 (`v3.0.0`)：公开胶片官方物性数据表全面核对与 38 波段引擎（`presets/spectral-film-v4/`）
针对早期自翻拍样本校准出的全部预设，使用**各厂家公开发布的官方技术数据表（38 波段 `380–750 nm`）**进行了系统核对，结合真实光学摄影镜头镀膜 UV 截止滤波（`T_LENS_UV`, `415 nm`）重构：

- **Kodak `H-1-5219t`、`H-1-5207t`、`E-7022` (Gold 200)、`E-4050` (Portra 400)、`H-1-2383t` 正片**：修正 V3 中 `2383` 印片红敏峰值（`650 nm → 693.7 nm`, `R² = 0.072 → 1.0`）与绿敏窄峰（`FWHM 50 → 10 nm`）、`5219` 青色染料主峰（`655 → 684.7 nm`）、`Gold 200` 窄带感色峰（`FWHM 32/31 nm`, `R² = 0.699 → 1.0`）、`Portra 400` 超宽蓝宽容度（`Dspan_B = 2.18`）与肤色匹配斜率（`[0.545, 0.553]`），以及 `5207` `stops → log10(H)` 单位换算修正。
- **InovisCoat `WOLFEN NC500` PDF 与 HARMAN `Phoenix II 200`**：直接从官方 PDF 矢量图数字化 Status M C-41 曲线（`Dmin [0.327, 0.566, 0.986]`、`Dspan ~ 1.30`），并将 `Phoenix II` 由类似一代的高反差调整为二代官方数据表对应的高宽容度平滑曲线。
- **光学取景镜头 UV 截止（`415 nm`）**：抑制饱和红色霓虹在 `380–405 nm` 二次反射重构上翘引起的近紫外漏电（彻底消除品红边，将 `[1.0, 0.10, 0.05]` 精准还原为纯正深绯红 `[0.858, 0.000, 0.014]`）。

| 官方公布物性曲线（实线）vs V3 高斯近似模型（虚线）全览图 |
| :---: |
| ![V4 官方物性曲线审计对比图](docs/images/v4-datasheet-curves-proof.png) |
| **全 7 大胶片 V3 vs V4 ColorChecker 24 色卡与灰阶分段对比** |
| ![V3 vs V4 ColorChecker 对比图](docs/images/v3-vs-v4-colorchecker-compare.png) |
| **45.7 MP ARM64 机内渲染 1:1 夜景霓虹对比：V3 vs V4（`CS800T` 绯红光晕与 `Phoenix II`）** |
| ![V3 vs V4 45.7MP 夜景霓虹对比](docs/images/v3-vs-v4-fullres-neon-compare.jpg) |
| **45.7 MP ARM64 机内渲染 Z8 公共日光 RAW 对比：V3 vs V4（`Gold 200`、`Phoenix II`、`Portra 400`、`250D`、`ORWO NC500`）** |
| ![V3 vs V4 45.7MP 日光 RAW 对比](docs/images/v3-vs-v4-daylight-stocks-compare.jpg) |

---

### 1. 真实 45.7 MP 尼康 Z8 夜景霓虹 — 1:1 原生像素 ARM64 机内管线（SOOC）实测对比
在 `qemu-aarch64` 原生 ARM64 环境下，基于 Wikimedia Commons 开放获取（CC BY 4.0，作者 `4300streetcar`）两张全尺寸尼康 Z8 实拍夜景原图（`8256×5504` *Veggie Galaxy* 与 `8234×5490` *Tainan Street Traffic*）端到端实机渲染。对比基线、V1 固件红晕、V3 CS800T Night、V3 Vision3 500T（完整 Remjet 防光晕层）及 V3 Harman Phoenix II：

| *Veggie Galaxy*（`8256×5504`）— 红色霓虹灯管、橱窗红色 `darling` 草书、白色串灯（1:1 原生像素局部放大） |
| :---: |
| ![Veggie Galaxy 45.7MP 1:1 霓虹放大对比](docs/images/v3-neon-1to1-crops-veggie-galaxy.jpg) |
| ***台南夜市街道*（`8234×5490`）— 深蓝 LED 招牌抑制与夜空路灯/车灯高光滚降（1:1 原生像素局部放大）** |
| ![Tainan Street 45.7MP 1:1 霓虹放大对比](docs/images/v3-neon-1to1-crops-tainan-street.jpg) |

---

### 2. 双通道光谱红色光晕物理演化（`V1 → V2 → V3`）
真实胶片的红色光晕只会在未吸收的 **580–690 nm 长波光线** 穿透感蓝下方的 **Carey Lea 黄色滤光层（约 496 nm 截止）** 并于片基背面产生全反射时发生——**纯蓝/青色 LED 不应错误泛红，而纯红霓虹必须形成浓烈深绯红光晕**。

![V1 vs V2 vs V3 六色光谱光晕物理验证图](docs/images/v3-halation-6bar-spectral-proof.png)

| 光晕内核版本（ARM64 逐字节一致） | 纯蓝光条 `dRGB` | 青色光条 `dRGB`（红通道误触发） | 纯绿光条 `dRGB` | 纯红霓虹 `dRGB`（外环 `G/R`） | 白光核→裙边 `G/R` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **V1 ARM64 (`style=3`)** | `[25.84, 8.63, 0.18]` | `[25.84, 8.63, 0.18]` | `[27.62, 9.73, -0.17]` | `[27.62, 9.73, -0.17]` (`-0.0`) | `0.440 → 0.145` |
| **V2 CS800T (`profile=0`)** | `[0.00, 0.00, 0.00]` | `[0.00, 0.00, 0.00]` | `[0.00, 0.00, 0.00]` | **`[2.17, 0.58, 0.47]`** *(被误压制)* | `0.547 → 0.124` |
| **V3 CS800T ARM64 (`style=4`)** | **`[0.00, 0.00, 0.00]`** | **`[0.06, 3.84, 0.14]`** *(抑制 99.8% 误红)* | **`[0.08, 4.54, -0.07]`** *(仅紧凑绿雾)* | **`[33.68, 3.70, -0.29]`** (**`0.057`**，恢复 **15.5×**) | **`0.578 → 0.227`** |
| **V3 Phoenix II ARM64 (`style=5`)** | **`[0.00, 0.00, 0.00]`** | `[0.10, 5.88, -0.17]` | `[0.03, 6.87, 0.00]` | **`[36.46, 11.92, -0.25]`** (`0.164` 琥珀) | `0.712 → 0.473` |

---

### 3. 全套 9 组 V3 36 波段光谱胶片预设与 7 片种实测颗粒 NPS
每套预设均以 36 波段（380–730 nm）光谱物理建模：Wyman–Sloan–Shirley CIE 1931 光谱匹配函数、Jakob–Hanika 非负平滑光谱上采样（中位往返 ΔE00 `0.00013`）、Carey Lea 496 nm 黄滤光片、Richards 特征曲线 + 3×3 DIR 化学层间抑制、**Hanson (1950) 曝光消耗型动态彩色成色剂掩模** 与 Beer–Lambert 染料密度读出（Kodak 2383 电影印片或 `455/525/630 nm` 窄带 RGB LED 扫描）：

| 全部 9 组 V3 预设 ARM64 QEMU 实机全景对比（`CS800T`、`Vision3 500T/250D`、`Gold 200`、`Portra 400`、`ORWO NC500`、`Phoenix II`） |
| :---: |
| ![Veggie Galaxy 全 9 组 V3 预设实机对比](docs/images/v3-arm64-all9-veggie-galaxy-grid.jpg) |
| **ColorChecker 24 色卡色彩还原对比 & 7 片种实测 1D 径向 Wiener 颗粒噪音功率谱（NPS）** |
| ![ColorChecker 对比与 1D Wiener 颗粒功率谱](docs/images/v2-spectral-palette-and-grain-nps.png) |

---

### 4. 全离线 6 标签 Web 暗房与 CIEDE2000 校准自测热力图

| 6 标签全离线 Web 暗房 + 通用 `.NP3` (`0310`) 转换工作台 | `729` 色块 CIEDE2000 校准自测热力图 |
| :---: | :---: |
| ![通用 NP3 转换工作台界面](docs/images/calibrator-ui-universal-np3.png) | ![729 色块 CIEDE2000 误差热力图](docs/images/calibrator-self-test-deltaE.png) |

---

## V4 官方物性表校准胶片全目录（`presets/spectral-film-v4/`）— 7 片种 / 15 预设

全部 15 个 V4 `33³ .cube` 与 15 个 OKLab 加权正则化 `.NP3`（`0310`）文件已预先构建并严格通过机内嵌入式 `cube.c` 兼容性检查（V3 历史预设保留在 `presets/spectral-film-v3/`）：

| 预设名称 | 官方数据与读出路径 | 建议白平衡 | 光晕 V3 配置 | 颗粒分组（实测频率质心 `fc`） | `.NP3` 中位 ΔE00 (全局 / 肤色) | 曲线变号次数 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `CS800T_Night_V4` | `H-1-5219t` C-41 + `2383` 印片 | `3200K–3800K` | Profile 0 (`Lvl 2`) | `CINEMA_500T` (`0.117`) | `4.02 / 3.33` | `1` |
| `CS800T_Day_V4` | `H-1-5219t` C-41 + `2383` 印片 | `5000K–5500K` | Profile 0 (`Lvl 1`) | `CINEMA_500T` (`0.117`) | `4.02 / 4.04` | `1` |
| `Vision3_500T_Night_V4` | `H-1-5219t` ECN-2 + `2383` 印片 | `3200K–3600K` | 关闭 *(含 Remjet)* | `CINEMA_500T` (`0.125`) | `3.80 / 3.61` | `1` |
| `Vision3_500T_Day_V4` | `H-1-5219t` ECN-2 + `2383` 印片 | `5000K–5500K` | 关闭 *(含 Remjet)* | `CINEMA_500T` (`0.125`) | `4.07 / 3.09` | `2` |
| `Vision3_250D_5207_V4` | `H-1-5207t` ECN-2 + `2383` 印片 | `5200K–5500K` | 关闭 *(含 Remjet)* | `FINE_T` (`0.140`) | `3.56 / 3.25` | `3` |
| `Kodak_Gold_200_V4` | `E-7022` Status M + RGB LED | `5500K–6000K` | 关闭 | `COARSE_C41` (`0.105`) | `3.59 / 2.58` | `2` |
| `Kodak_Portra_400_V4` | `E-4050` Status M + RGB LED | `Auto / 5200K–5600K` | 关闭 | `FINE_T` (`0.131`) | `3.36 / 2.44` | `0` |
| `ORWO_NC500_V4` | InovisCoat PDF Status M + LED | `5200K–5800K` | 关闭 | `COARSE_C41` (`0.090`) | `3.78 / 2.70` | `1` |
| `Harman_Phoenix_II_V4` | HARMAN Tech Info + LED | `5000K–5500K` | Profile 1 琥珀 (`Lvl 2`) | `COARSE_C41` (`0.084`) | `2.87 / 2.32` | `2` |
| *影院高光留白版 (3)* (`presets-cinema/`) | `2383` 高光肩区留白 | 同对应片种 | 同对应片种 | 同对应片种 | `3.32 – 3.87` | `1` |
| *虚拟 LED 扫描版 (3)* (`presets-scanner/`) | RGB LED (`455/525/630 nm`) | 同对应片种 | 同对应片种 | 同对应片种 | `2.60 – 3.05` | `0` |

## V3 光谱胶片预设全目录（`presets/spectral-film-v3/`）— 7 片种 / 15 预设

全部 15 个 `33³ .cube` 与 15 个 OKLab 加权正则化 `.NP3`（`0310`）文件已预先构建并严格通过机内嵌入式 `cube.c` 兼容性检查：

| 预设名称 | 物理读出路径 | 建议白平衡 | 光晕 V3 配置 | 颗粒分组（实测频率质心 `fc`） | `.NP3` 中位 ΔE00 (全局 / 肤色) | 曲线变号次数 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `CS800T_Night_V3` | 2383 正片印片 | `3200K–3800K` | Profile 0 (`Lvl 2`) | `CINEMA_500T` (`0.117`) | `3.36 / 2.28` | `3` |
| `CS800T_Day_V3` | 2383 正片印片 | `5000K–5500K` | Profile 0 (`Lvl 1`) | `CINEMA_500T` (`0.117`) | `2.89 / 2.38` | `2` |
| `Vision3_500T_Night_V3` | 2383 正片印片 | `3200K–3600K` | 关闭 *(含 Remjet)* | `CINEMA_500T` (`0.125`) | `2.98 / 1.71` | `2` |
| `Vision3_500T_Day_V3` | 2383 正片印片 | `5000K–5500K` | 关闭 *(含 Remjet)* | `CINEMA_500T` (`0.125`) | `2.96 / 2.20` | `0` |
| `Vision3_250D_5207_V3` | 2383 正片印片 | `5200K–5500K` | 关闭 *(含 Remjet)* | `FINE_T` (`0.140`) | `2.90 / 2.39` | `2` |
| `Kodak_Gold_200_V3` | RGB LED 直扫 | `5500K–6000K` | 关闭 | `COARSE_C41` (`0.105`) | `2.80 / 1.79` | `0` |
| `Kodak_Portra_400_V3` | RGB LED 直扫 | `Auto / 5200K–5600K` | 关闭 | `FINE_T` (`0.131`) | `3.11 / 1.85` | `0` |
| `ORWO_NC500_V3` | RGB LED 直扫 | `5200K–5800K` | 关闭 | `COARSE_C41` (`0.090`) | `3.10 / 1.43` | `3` |
| `Harman_Phoenix_II_V3` | RGB LED 直扫 | `5000K–5500K` | Profile 1 琥珀 (`Lvl 2`) | `COARSE_C41` (`0.084`) | `3.74 / 3.36` | `2` |
| *影院高光留白版 (3)* (`presets-cinema/`) | 2383 高光肩区留白 | 同对应片种 | 同对应片种 | 同对应片种 | `2.72 – 3.33` | `2` |
| *虚拟 LED 扫描版 (3)* (`presets-scanner/`) | RGB LED (`455/525/630 nm`) | 同对应片种 | 同对应片种 | 同对应片种 | `2.51 – 3.08` | `2 – 3` |

*原初 V1 CineStill 800T 开源预设继续完整保留于 [`presets/cinestill-800t/`](presets/cinestill-800t/)。*

---

## 快速上手与命令示例

### 1. 原厂尼康相机或后期软件直接使用 V5 预设
```bash
# 示例 A：尼康 EXPEED 7 原厂未改机机身（Z8/Zf/Z6III/Z9/Z50II/Z5II/ZR）及 NX Studio
# 直接将任意 V5 2383 印片或直出原片 .NP3 (0310) 拷入存储卡 NIKON/CUSTOMPC/ 目录即可加载：
cp presets/spectral-film-v5/presets/CS800T_Night_V5.NP3 /path/to/CARD/NIKON/CUSTOMPC/
cp presets/spectral-film-v5/presets-direct-negative/CS800T_Night_DirectNeg_V5.NP3 /path/to/CARD/NIKON/CUSTOMPC/
cp presets/spectral-film-v5/presets/Kodak_Portra_400_V5.NP3 /path/to/CARD/NIKON/CUSTOMPC/

# 示例 B：DaVinci Resolve / Lightroom / 外置监视器 / Fenestra-Z8
# 直接导入 presets/spectral-film-v5/presets-direct-negative/CS800T_Night_DirectNeg_V5_33.cube
# 或 2383 印片模拟版 presets/spectral-film-v5/presets/Vision3_500T_Night_V5_33.cube
```

### 2. 启动 100% 离线 6 标签 Web 暗房界面
```bash
pip install -r calibrator/requirements.txt
./calibrator/start_calibrator_ui.sh     # Windows 用户双击 calibrator\start_calibrator_ui.bat
# 浏览器打开 http://127.0.0.1:8765（可在 Tab 02 点击 Load Synthetic Demo 一键体验）
```

### 3. `.cube` 转 `.NP3` (`0310`)、跨机校准与 V5 全套重编译
```bash
# 任意 .cube 一键转尼康 EXPEED 7 灵活优化校准 .NP3 (0310)
python3 calibrator/np3_format.py convert my_film_look.cube --out ClassicFilm.NP3 --name "ClassicFilm"
python3 calibrator/np3_format.py validate ClassicFilm.NP3

# 拍摄色卡对比拟合（同时输出 33^3 .cube 与匹配 .NP3）
python3 calibrator/calibrate_lut.py \
  --source target_camera_chart.tif --target reference_look_chart.tif \
  --preset nikon-expeed7-np3 --out-cube out/MyLook_33.cube --out-np3 out/MyLook.NP3 --np3-name "MyLook"

# 从头重新生成全部 17 组 V5 抗断层光谱与直出负片预设
python3 presets/spectral-film-v5/build_v5_spectral_presets.py --out-root presets/spectral-film-v5
```

### 4. 编译净室版 Halation V6 C 参考内核（`z8-firmware/halation-v6/`）
```bash
cd z8-firmware/halation-v6
clang -O2 -Wall -Wextra -Werror -DHZ6_CLI_HOST=1 z8_halation_v6.c -o /tmp/z8_halation_v6_host
/tmp/z8_halation_v6_host in.y in.uv out.y out.uv 8256 5504 0 2 0   # profile=0 (CS800T 写实)
/tmp/z8_halation_v6_host in.y in.uv out.y out.uv 8256 5504 2 2 0   # profile=2 (CS800T 电影远尾)
```

### 5. 运行全套自动化验证（`39` 项 `pytest` 用例，零专有文件依赖）
```bash
PYTHONDONTWRITEBYTECODE=1 pytest -v -p no:cacheprovider
```

---

## 相机与软件兼容性矩阵

| 目标机身 / 软件 | 推荐输出格式 | 免改固件直用？ | 说明 |
| :--- | :---: | :---: | :--- |
| **Nikon Z6III / Z8 (`C3.00+`) / Z9 (`C5.10+`) / Zf (`C2.00+`) / Z50II / Z5II / ZR** | `.NP3` (`0310`) | **是（原生支持）** | 拷入 `NIKON/CUSTOMPC/`；与完整 `33³` LUT 中位 OKLab 色差仅 `2.51–3.74` ΔE00 |
| **Nikon NX Studio (`v1.7.0+`)** | `.NP3` (`0310`) | **是（原生支持）** | 支持导入查看、RAW 预览与无损套用导出 |
| **尼康 EXPEED 6（`Z6 / Z7 / Z6II / Z7II / Z5 / Zfc / Z30 / Z50`）** | `33³ / 65³ .cube` | 建议后期套用 | 机身仅支持 `.NP3 0300`（无调色混合器与 3 向分级） |
| **索尼 / 佳能 / 富士 / 徕卡 / 松下 / DaVinci Resolve / Lightroom** | `17³ / 33³ / 65³ .cube` | **是（通用工业标准）** | 严格符合嵌入式 `cube.c` 约束（`<= 33³`, `<= 2 MiB`） |
| **尼康 Z8 HLG / 10-bit HEIF (`.HIF`)** *(配套固件)* | — | **暂不支持（安全旁路）** | 固件渲染管线为 8-bit SDR `Rec.709/sRGB`（`NV16`/`NV12`）；10-bit `.HIF` 会安全无损旁路，NEF RAW 始终 `0-diff` |

---

## 许可协议、商业摄影豁免与配套 Z8 固件分支

> **与 `fenestra-z8` 统一采用 `CC BY-NC-SA 4.0` + [`EXCEPTIONS.md`](EXCEPTIONS.md)**：  
> - **明确允许商业摄影与后期调色**：您可免费将本仓库工具、`.cube` 3D LUT 与 `.NP3` 预设用于机内直出或后期调色（NX Studio / 达芬奇 / Lightroom / Capture One）进行商业拍摄与视频制作，成片不受协议传染、无需署名。
> - **禁止倒卖与商业再分发**：**不允许**出售、出租、收费分发本仓库代码、`.cube` LUT、`.NP3` 预设包、固件内核，或向第三方提供有偿预设打包、安装与刷机服务。
> - **净室与边界声明**：本仓库仍**不含**任何原厂固件二进制（`main.main`、`Z_8_*.bin`）、`*.BIN` 颗粒文件、私有相机 RAW 像素或任何 `GPL-3.0-only` 代码（如 `layer0_provider.c` 仍独立维护于外部衍生仓库 **[`SweetSourFox/fenestra-z8`](https://github.com/SweetSourFox/fenestra-z8)**）。
> - **历史版本说明**：此前已发布的 `v1.0.0` ~ `v3.3.0` 版本仍适用当时授予的 MIT 许可，本协议自切换提交起对后续内容与版本生效。

上游 MIT 参考项目、技术来源与 Wikimedia Commons **CC BY 4.0** 实拍测试原图完整署名见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。
