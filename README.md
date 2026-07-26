# Nyquist Prüfungslabor / Nyquist 考试做题工具

这是一个完全在本机运行的 Regelungstechnik 1 考试辅助工具。它把 Nyquist 题分成六个独立步骤，并生成可打印的离线 HTML 报告。

## 启动

1. 双击 `start_nyquist_exam_tool.cmd`。
2. 如果提示缺少依赖，在此文件夹打开终端并执行：

   ```powershell
   py -3 -m pip install -r requirements.txt
   ```

3. 安装完成后重新双击启动脚本。

Python 3.10 或更高版本通常已经包含 Tkinter。若窗口无法创建，请在 Python 安装程序中启用 **tcl/tk and IDLE**。

## 使用方法

1. 选择 `WS25/26`、`SS25` 预设，或选择“Eigene Aufgabe / 自定义题目”。
2. 选择输入方式：
   - 直接输入开环 `G0(s)`；
   - 分别输入 `GR(s)`、`GS(s)`、`GM(s)`，工具计算 `G0=GR*GS*GM`。
3. 表达式中：
   - 平方可写成 `s^2` 或 `s**2`；
   - 乘法必须写 `*`，例如 `3*K/(s+1)`；
   - 小数使用点，例如 `0.3`。
4. “数值替换”使用 `名称=数值`，多个参数用逗号分开，例如：

   ```text
   T=0.5, a=2
   ```

5. 如果传递函数含一个待分析的环路增益，请填写“增益符号”，例如 `KR`，并给出绘图使用的具体增益值。
6. 在“支撑频率”中按题目顺序输入数值。可分别勾选：
   - `ω = 0`
   - `ω → ∞`
   - `Re G₀ = 0`（与虚轴交点）
   - `Im G₀ = 0`（与实轴交点）
7. 点击“重新计算”。结果分别显示在：
   - 01 Modellierung / 开环建模
   - 02 Real- und Imaginärteil / 实部与虚部
   - 03 Betrag und Phase / 幅值与相位
   - 04 Stützstellen / 支撑点
   - 05 Ortskurve / Nyquist 曲线
   - 06 Nyquist-Auswertung / 稳定性
8. 在“05 Ortskurve”中选择：
   - **考试答案视图**：只画 `ω ≥ 0`，与试卷作图方式一致；
   - **完整 Nyquist 视图**：画正、负频率支路。
9. 点击“导出离线 HTML”，即可保存一个不需要网络的报告。HTML 会跟随当前曲线视图，可直接打开或打印为 PDF。

支撑点页面会生成两张分开的横向考试表：`Re/Im` 表与 `Betrag/Phase` 表。含正符号增益时保留 `K_R` 形式，其余数值最多显示三位小数。

曲线显示模式只影响界面与导出的图片；环绕数 `N`、`P/Z` 和稳定性始终按完整 Nyquist 曲线计算。

## 默认模型

- 连续时间、实系数、严格真有理的 SISO 系统；
- 单位负反馈；
- 普通 Nyquist 判据；
- 若开环在虚轴上有极点，工具会保留可计算的公式，但停止给出普通 Nyquist 稳定结论，并提示需要修正绕行。

## 内置试题

- **WS25/26**：

  ```text
  G0(s) = 3*KR/((s+1)*(9*s^2+18*s+1))
  ```

  该预设会补充 `0`、`∞` 和两个坐标轴交点。参考答案支撑表中的若干虚部值与给定 `G0(s)` 不一致，工具会显示勘误提示，并始终按传递函数重新计算。

- **SS25**：

  ```text
  GR(s) = 2
  GS(s) = 1/((s+2)*(s^2+0.3*s+1))
  GM(s) = 1
  ```

  该预设默认只显示题面给出的 8 个支撑频率，不额外补特殊点。

内置题的支撑点由传递函数实时重新计算，不会照抄答案页中的近似表格；因此也能用于发现答案表的舍入或录入错误。

## 文件说明

- `app.py`：Tkinter 图形界面；
- `solver.py`：符号推导、数值计算和 Nyquist 判据；
- `report.py`：独立 HTML 报告；
- `test_solver.py`、`test_report.py`：自动验证；
- `start_nyquist_exam_tool.cmd`：Windows 双击启动入口。

开发或修改后可在本文件夹运行：

```powershell
python -m unittest discover -v
```

## 隐私

所有计算均在本机完成。工具不需要账号，也不会上传传递函数、参数或导出的报告。

## Lizenz / 许可证

本项目采用 [MIT License](LICENSE)，版权所有 © 2026 InselDonut。
