# Open Camera Color Studio

[English](README.md) | **简体中文** · [更新日志 (`v2.0.0`)](CHANGELOG.md) · [配套 Z8 固件分支 (`fenestra-z8`)](https://github.com/SweetSourFox/fenestra-z8/tree/feat/red-halation-per-np3)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/badge/Release-v2.0.0-brightgreen.svg)](CHANGELOG.md)
[![Spectral Film Suite](https://img.shields.io/badge/Spectral_Film_V3-7_片种_%2F_15_预设-orange.svg)](presets/spectral-film-v3/)
[![Stock Nikon EXPEED 7](https://img.shields.io/badge/Nikon_.NP3_(0310)-原厂固件免改直用-purple.svg)](presets/spectral-film-v3/presets/)

**100% 纯净 MIT 许可 · 跨品牌相机 3D LUT 色彩校准器 · 通用尼康灵活优化校准 `.NP3` (`0310`) 工作台 · V3 36 波段物理光谱胶片复刻套件（7 片种 / 15 预设）· 净室版双通道光谱红晕 C 参考内核（`z8_halation_v3.h`）· 实测颗粒 NPS 合成工具**

> **原厂固件零修改直用**：直接把任意 `.NP3`（`0310`）文件复制进存储卡 `NIKON/CUSTOMPC/` 目录，即可用于**尼康 EXPEED 7 原厂固件机身**（`Z6III`、`Z8 C3.00+`、`Z9 C5.10+`、`Zf C2.00+`、`Z50II`、`Z5II`、`ZR`）及 **Nikon NX Studio 1.7.0+**；也可将任意 `33³ .cube` 3D LUT 直接导入 DaVinci Resolve、Lightroom、Capture One 或其他品牌无反相机的机内实时 LUT。

---

## 可视化效果实拍与物理验证展示（`v2.0.0`）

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

### 1. 原厂尼康相机或后期软件直接使用预设
```bash
# 示例 A：尼康 EXPEED 7 原厂未改机机身（Z8/Zf/Z6III/Z9/Z50II/Z5II/ZR）及 NX Studio
# 直接将任意 .NP3 (0310) 拷入存储卡 NIKON/CUSTOMPC/ 目录即可加载：
cp presets/spectral-film-v3/presets/CS800T_Night_V3.NP3 /path/to/CARD/NIKON/CUSTOMPC/
cp presets/spectral-film-v3/presets/Kodak_Portra_400_V3.NP3 /path/to/CARD/NIKON/CUSTOMPC/

# 示例 B：DaVinci Resolve / Lightroom / 外置监视器 / Fenestra-Z8
# 直接导入 presets/spectral-film-v3/presets/Vision3_500T_Night_V3_33.cube
# 或影院留白肩区版 presets/spectral-film-v3/presets-cinema/CS800T_Night_V3_Cinema_33.cube
```

### 2. 启动 100% 离线 6 标签 Web 暗房界面
```bash
pip install -r calibrator/requirements.txt
./calibrator/start_calibrator_ui.sh     # Windows 用户双击 calibrator\start_calibrator_ui.bat
# 浏览器打开 http://127.0.0.1:8765（可在 Tab 02 点击 Load Synthetic Demo 一键体验）
```

### 3. `.cube` 转 `.NP3` (`0310`)、跨机校准与 V3 全套重编译
```bash
# 任意 .cube 一键转尼康 EXPEED 7 灵活优化校准 .NP3 (0310)
python3 calibrator/np3_format.py convert my_film_look.cube --out ClassicFilm.NP3 --name "ClassicFilm"
python3 calibrator/np3_format.py validate ClassicFilm.NP3

# 拍摄色卡对比拟合（同时输出 33^3 .cube 与匹配 .NP3）
python3 calibrator/calibrate_lut.py \
  --source target_camera_chart.tif --target reference_look_chart.tif \
  --preset nikon-expeed7-np3 --out-cube out/MyLook_33.cube --out-np3 out/MyLook.NP3 --np3-name "MyLook"

# 从头重新生成全部 15 组 V3 光谱预设
python3 presets/spectral-film-v3/build_v3_spectral_presets.py --out-root presets/spectral-film-v3
```

### 4. 编译 MIT 净室版 V3 光谱红晕 C 参考内核（`z8-firmware/halation-v3/`）
```bash
cd z8-firmware/halation-v3
clang-21 -O2 -Wall -Wextra -Werror z8_halation_v3.c -o /tmp/z8_halation_v3_host
/tmp/z8_halation_v3_host in.y in.uv out.y out.uv 8256 5504 0 2   # profile=0 (CS800T), level=2
```

### 5. 运行全套自动化验证（`28` 项 `pytest` 用例，零专有文件依赖）
```bash
PYTHONDONTWRITEBYTECODE=1 pytest -v -p no:cacheprovider calibrator/tests/ presets/cinestill-800t/ presets/spectral-film-v3/
```

---

## 相机与软件兼容性矩阵

| 目标机身 / 软件 | 推荐输出格式 | 免改固件直用？ | 说明 |
| :--- | :---: | :---: | :--- |
| **Nikon Z6III / Z8 (`C3.00+`) / Z9 (`C5.10+`) / Zf (`C2.00+`) / Z50II / Z5II / ZR** | `.NP3` (`0310`) | **是（原生支持）** | 拷入 `NIKON/CUSTOMPC/`；与完整 `33³` LUT 中位 OKLab 色差仅 `2.51–3.74` ΔE00 |
| **Nikon NX Studio (`v1.7.0+`)** | `.NP3` (`0310`) | **是（原生支持）** | 支持导入查看、RAW 预览与无损套用导出 |
| **尼康 EXPEED 6（`Z6 / Z7 / Z6II / Z7II / Z5 / Zfc / Z30 / Z50`）** | `33³ / 65³ .cube` | 建议后期套用 | 机身仅支持 `.NP3 0300`（无调色混合器与 3 向分级） |
| **索尼 / 佳能 / 富士 / 徕卡 / 松下 / DaVinci Resolve / Lightroom** | `17³ / 33³ / 65³ .cube` | **是（通用工业标准）** | 严格符合嵌入式 `cube.c` 约束（`<= 33³`, `<= 2 MiB`） |

---

## 配套 Z8 固件分支与严格许可证边界

> **许可证隔离声明**：  
> 本仓库严格保持 **100% 纯净 MIT 许可**，**不含**任何原厂固件二进制（`main.main`、`Z_8_*.bin`）、`*.BIN` 颗粒文件、私有相机 RAW 像素或任何 `CC BY-NC-SA 4.0` / `GPL-3.0-only` 代码。  
> 所有尼康 Z8 C3.11 固件层面补丁（单槽 NP3 绑定 `hdf_style`、`832 B dma_buf` 修复及 LiveView / EVF / 45.7 MP 静态直出之前的 Pre-LUT 物理红晕）全部独立维护于外部衍生仓库 **[`SweetSourFox/fenestra-z8` (`feat/red-halation-per-np3`)](https://github.com/SweetSourFox/fenestra-z8/tree/feat/red-halation-per-np3)**，完整遵循上游 `CC BY-NC-SA 4.0 + EXCEPTIONS.md` 与 `GPL-3.0-only` 协议。

技术来源与 Wikimedia Commons **CC BY 4.0** 实拍测试原图完整署名见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。
