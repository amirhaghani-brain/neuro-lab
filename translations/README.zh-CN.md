<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/wordmark.png" alt="NeuroLab" width="600">
</p>

<p align="center">
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/README.md">English</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.fr.md">Français</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.de.md">Deutsch</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.fa.md">فارسی</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.ar.md">العربية</a> ·
  <b>简体中文</b>
</p>

<p align="center">
  <b>动手搭建神经元，学会它们如何计算。然后测量、建模并连接你自己的神经元。</b><br>
  一个在你自己电脑上运行的窗口，背后有 30 件工具。免费、开源、可离线使用。
</p>

<p align="center">
  <a href="https://pypi.org/project/neurolab-cli/"><img src="https://img.shields.io/pypi/v/neurolab-cli?color=14b8a6" alt="PyPI"></a>
  <a href="https://pypi.org/project/neurolab-cli/"><img src="https://img.shields.io/pypi/pyversions/neurolab-cli" alt="Python"></a>
  <a href="https://github.com/amirhaghani-brain/neuro-lab/actions/workflows/ci.yml"><img src="https://github.com/amirhaghani-brain/neuro-lab/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-8b5cf6" alt="MIT"></a>
  <a href="https://hub.xerj.org/contributors/amirhaghani-brain"><img src="https://hub.xerj.org/contributors/amirhaghani-brain/badge.svg" alt="XERJ Corpus Hub contributor"></a>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/station.jpg" alt="工作站：左边是十七行文本，右边是这些文本描述的一百个有节律放电的神经元，下方是其中一个神经元的方程" width="900">
</p>

> 本文译自[英文版 README](https://github.com/amirhaghani-brain/neuro-lab/blob/main/README.md)，对应版本 0.5.0。如有出入，以英文版为准。应用本身及其指南目前只有英文版。

## 获取

**一个文件，无需安装**。从[发布页面](https://github.com/amirhaghani-brain/neuro-lab/releases)下载 `NeuroLab-0.5.0-x86_64.AppImage`，允许它运行，然后双击打开。它可以在 2019 年以来的任何 64 位 Linux 上运行，并自带 Python。

```bash
chmod +x NeuroLab-*-x86_64.AppImage
```

**或者使用 Python** 3.10 或更新版本：

```bash
pip install https://github.com/amirhaghani-brain/neuro-lab/releases/download/v0.5.0/neurolab_cli-0.5.0-py3-none-any.whl
lab studio                  # 窗口
lab                         # 终端里的同一套工具
```

PyPI 上仍是没有窗口的旧版本 0.1.7，所以只运行 `pip install neurolab-cli` 得不到这个版本。装好 0.5.0 之后，`pip install neo h5py scipy` 可以增加对 NWB、ABF、MATLAB 等文件的读取，`pip install brian2 neuron nengo snntorch` 可以增加其他模拟器。

## Studio（工作室）

### 在搭建中学习

十一个项目，从一个会漏电的神经元，到一个遵循你的规则的大脑。你先猜测，再写出缺少的那一行，马上就能看到它的作用。数学和术语会在你需要的时候讲解，而不是提前灌输。

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/learn.jpg" alt="学习项目列表，每个项目都标明所教的数学" width="800">
</p>

### 写一个神经元

**Neuro** 是一种描述神经元的小语言。文本里的一个方程就是细胞里的一个方程：多写一行，细胞就多一种电流；多写一个词，细胞就多一个邻居。

```
neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 20 ms
  fire when v > -50, then v = -60, pause 2 ms

cell leaky A
push A with 20
```

在你输入的同时，Station（工作站）会实时展示这个神经元：三维的细胞、它的电压、它的脉冲（spike，即动作电位），以及方程中每一项此刻的数值。Python 脚本也可以在那里运行，用 `import neurolab as nl` 就能使用整个引擎。

### 连接网络

在画布上，你可以画出什么连到哪里。一个模块可以是数据、方程、神经元、会学习的网络、脚本，也可以是你自己做的模块。

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/canvas.jpg" alt="十个各只认识一个数字的小网络，正在识别一个手绘的 3" width="900">
</p>

这里的十个网络各自学会了找出一个数字。它们合在一起，能认出 1,797 个手写数字中的 96.4%，而这些数字它们此前都没有见过。

### 走进大脑

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/brain.jpg" alt="活的大脑：76 个脑区及其活动、模型的调节旋钮，以及五个脑叶的波形" width="900">
</p>

76 个脑区，以及它们的节律和连接。你可以让它入睡，可以引发一次癫痫发作并切断两个半球之间的桥梁，也可以在脚本里给它一条你自己的规则。`lab brain build` 会用健康成年人实测的脑连接构建一个大脑，并对照他们的 fMRI 给它评分。

**哪些是真实的**：数值、活动、连接和解剖结构（多位受试者扫描结果的平均）。**哪些是为了好看而画的**：按规则生长出来的神经元分支，以及沿分支移动的光。画面自己也会在 “What is real here?”（这里哪些是真实的？）下说明这一点。

### 打开整个大脑的连接图

```bash
lab connectome get worm               # 一条线虫的每个神经元，连同分支
lab connectome run fly -d sugar-shiu=100 --watch MN9
```

连接组（connectome）是一张地图，记录了每个神经元以及它与谁相连。NeuroLab 可以打开已发表的线虫和果蝇连接组（果蝇有 138,639 个神经元、1,510 万个连接），用三维方式画出来，并让它们运行。给果蝇一点糖，负责抬起口器进食的那个神经元就会放电，强度与[已发表的模型](https://doi.org/10.1038/s41586-024-07763-9)一致。再加一点苦味，它就会沉默。你可以移除神经元、改动一个连接、打开你自己的表格，或者按规则生长出一个新的连接组。

## 工具

在 Studio 里，每件工具都放在它所回答的问题之下；在终端里，它是一条命令。你在一边做的事，在另一边也能找到。

### 打开一段记录并理解它

```bash
lab open cell1.abf
```

支持 CSV、NumPy、MATLAB，以及 [Neo](https://neo.readthedocs.io) 能读取的所有格式，例如 ABF、NWB、Spike2、Blackrock 和 Plexon。你会得到图形、一句关于每个神经元如何放电的描述，以及对记录本身的检查：信号削顶、漂移、脉冲太少、一个单元里混有多个神经元。如果 NeuroLab 不得不猜测单位或阈值，它会告诉你猜的是什么。

### 用你自己的数据拟合一个神经元

```bash
lab fit cell1.abf --model adex
```

记录的最后 30% 会被留出来当作考试，所以分数反映的是模型在从未见过的数据上的表现。结果的最后会给出一条命令，用来模拟你拟合出的神经元。如果只有脉冲时间，很多种神经元都能解释这些数据，NeuroLab 会直接告诉你，而不是把这一点藏起来。

分数高并不说明一切：脉冲可能是对的，而某个参数值却不对。因此 `lab check last` 会为你拟合出的神经元制作三个带噪声的副本，它们的真实参数值是已知的，然后重新拟合一遍。接着它会列出哪些值确实能由你的记录确定，哪些只是粗略的，哪些不应该写进报告。它给出的数字是你至少要考虑的误差，而不是误差棒，因为没有哪个真实神经元与模型完全相同。

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/report.png" alt="一份报告：记录到的电压与拟合模型叠放在一起" width="760">
</p>

### 一行命令完成模拟

```bash
lab sim izhikevich chattering
lab sim adex adapting --sweep I=200:900:8        # 一整条 f-I 曲线
lab sim hh --stimulus ramp -p I=30
lab sim network slow-waves                       # 2,500 个相连的神经元
lab sim brain rest --silence "left precentral"   # 76 个脑区
```

| 模型 | 说明 | 来源 |
| :--- | :--- | :--- |
| `lif` | 漏电整合发放模型（leaky integrate-and-fire） | |
| `izhikevich` | 两个方程，涵盖大多数皮层放电模式 | Izhikevich 2003 |
| `adex` | 自适应指数模型，参数可以测量 | Brette & Gerstner 2005 |
| `hh` | Hodgkin-Huxley 模型 | Hodgkin & Huxley 1952 |
| `network` | 兴奋与抑制平衡的网络 | Brunel 2000 |
| `brain` | 76 个脑区，每个都是一个神经团（neural mass） | Jansen & Rit 1995 |

`lab models adex` 会显示每个参数、它的单位和含义。软件还附带更多神经元（Morris-Lecar、FitzHugh-Nagumo、Wang-Buzsaki、丘脑神经元、皮层神经元）和网络（gamma 与 beta 节律、决策、工作记忆、学习），它们都是文本文件，你可以复制并修改。

### 理解它为什么放电

```bash
lab phase morris-lecar --explore      # 可以动手试的相平面
lab bifurcation hh --along I=0:180    # 静息态在哪里失稳，如何失稳
lab map adex --x I=0:1000 --y b=0:200 # 一张图上的数千个神经元
lab sensitivity adex                  # 哪些参数必须了解得很准确
```

### 更深入地分析一段记录

```bash
lab data get human-neuron             # 一个活的人类神经元，来自艾伦研究所
lab analyze cell human-neuron         # 电阻、时间常数、基强度、增益
lab analyze pairs practice/links      # 哪个神经元驱动哪个
lab analyze rhythm eeg-rest           # 从背景中分辨出的节律
```

### 用它来构建：神经工程

```bash
lab sort practice/tetrode             # 哪个脉冲来自哪个神经元
lab decode eeg-imagine                # 手还是脚？从头皮信号中读出
lab stim nerve --shape biphasic       # 哪种刺激能引起兴奋，它的电荷是否安全
lab stim loop beta                    # 在节律的恰当时刻给出刺激
```

每个分数都来自方法没有见过的数据，旁边还会列出随机猜测的结果。

### 判断结果是否可信

```bash
lab accuracy      # 74 个已知答案，在你的电脑上重新计算
lab check last    # 换用更细的时间步长和其他随机种子，这次运行的结果还成立吗？
                  # 对于拟合：记录究竟能确定哪些值？
```

`lab accuracy` 把 NeuroLab 与纸上推导出的解、论文中印出的数字，以及 NEURON 和 NEST 进行比较，并显示每一项相差多少：Hodgkin 和 Huxley 在 1952 年让动作电位沿枪乌贼的轴突传导，它在这里的速度是每秒 18.7 米，在他们的论文里是 18.8 米。

单个 `lif`、`izhikevich` 和 `adex` 神经元在每次模拟时都会接受检查。时间步长太粗会悄悄产生错误的脉冲，而这项检查能发现它。

### 重复与比较

```bash
lab results
lab repeat 3                  # 直到最后一位数字都相同吗？
lab repeat 3 -p I=350         # 只改动一处
lab compare 1 2               # 两次运行，或一次运行与一段记录
lab export last model.rs      # 同一个神经元，写成 Rust，或用于 NEURON、NEST、Brian 2
lab import cell.nml           # 来自 NeuroML 或 XPPAUT 的模型，转成可以修改的程序
```

每次运行都会把设置、数据和生成它的命令保存在 `results/` 下的一个普通文件夹里。

不同的模拟器也可以一起使用。在 Brian 2、NEURON、Nengo、snnTorch 或 Neo 脚本里加上两行，它的结果就会进入同一个列表：

```python
import neurolab
neurolab.save(spike_monitor, voltage_monitor, title="My network")
```

### 扩展它，并分享你的作品

```bash
lab new tool irregular        # 你自己的工具：一个 Python 函数，生成后即可使用
lab tool irregular last       # 它和其他工具一样有表单、图表和报告
lab new reader our-amplifier  # 打开一种 NeuroLab 不认识的文件
lab pack make my-lab          # 把模型、工具、模块、画布和连接组放进一个文件
lab pack look my-lab.neuropack
```

来自他人的 Python 代码，在你表示信任之前绝不会运行。

## 在终端里

`lab` 会打开一个仪表板，里面有同样的工具、一个可以转动旋钮调节的实时神经元，以及你的运行记录。按 `o` 可以从那里打开 Studio，按 `?` 会列出所有按键。

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/dashboard.png" alt="终端里的仪表板：左边是旋转的大脑，右边是可以做的事和最近的运行" width="800">
</p>

```bash
lab example                        # 生成一段用来试验的记录
lab open data/example-cell.csv     # 里面有什么，质量好吗？
lab fit data/example-cell.csv      # 找出行为与它相似的模型神经元
lab show last --report             # 在浏览器中打开交互式报告
lab docs                           # 指南：课程、方法和所有命令
```

## 你的脚本和框架

```bash
lab new brian2 cortex.py      # 从一个能运行的示例开始
lab run models/cortex.py      # 运行它；如果缺少什么，会告诉你该安装什么
lab doctor                    # 装了什么，能启动吗？
```

| 按键 | 框架 | 文件夹 | 示例 |
| :-: | :--- | :--- | :--- |
| `1` | JupyterLab | `notebooks/` | 从零开始写一个神经元，并与精确解核对 |
| `2` | Brian 2 | `models/` | 由 1,000 个神经元组成的平衡网络 |
| `3` | NEURON | `models/` | 一个带树突的细胞体 |
| `4` | Nengo | `models/` | 一组神经元保存两个数，下一组求它们的平方 |
| `5` | snnTorch | `models/` | 一个会学习的脉冲神经网络分类器 |
| `6` | Neo 和 Elephant | `analysis/` | 多次试验的脉冲序列统计 |

## 与 AI 助手一起使用

`lab mcp` 让支持 [Model Context Protocol](https://modelcontextprotocol.io) 的助手使用同一个引擎，这样它会去测量和模拟，而不是猜测。在 Claude Code 中：

```bash
claude mcp add neurolab -- lab -w /path/to/your/project mcp
```

每个回答都会给出能重现它的命令，方便你自己核对。

## 隐私

NeuroLab 没有账号，没有遥测，也不会向任何地方发送任何内容。只有当你用 `lab data get` 或 `lab brain build` 索取公开数据时，它才会使用网络。每份报告都是单个文件，可以离线打开。

<details>
<summary><b>所有命令</b></summary>

<br>

| 命令 | 作用 |
| :--- | :--- |
| `lab studio` · `lab` | 窗口；终端里的仪表板 |
| `lab flow` | 不打开窗口，直接运行画布 |
| `lab desktop` | 把 NeuroLab 加入应用程序菜单 |
| `lab sim` · `lab models` | 模拟；列出模型、预设和参数 |
| `lab open` · `lab fit` · `lab example` | 记录：查看、拟合神经元、生成一段用来试验 |
| `lab analyze` | 深入分析：`cell`、`trains`、`pairs`、`rhythm`、`trigger`、`crowd` |
| `lab check` · `lab accuracy` | 检验一次运行、一段记录，或 NeuroLab 本身 |
| `lab phase` · `bifurcation` · `map` · `sensitivity` | 理解一个模型 |
| `lab sort` · `lab decode` · `lab stim` | 神经工程 |
| `lab data` | 公开的测量数据和练习用记录 |
| `lab results` · `show` · `repeat` · `compare` · `export` | 已保存的运行 |
| `lab brain` | 三维大脑，以及工坊：`build`、`tune`、`learn`、`zoom`、`lesion` |
| `lab new` · `run` · `list` · `find` · `editor` | 脚本和笔记本 |
| `lab tool` · `lab pack` | 你自己的工具，以及用来分享它们的单个文件 |
| `lab projects` · `lab doctor` | 切换项目；查看已安装的内容 |
| `lab docs` | 课程、指南和参考 |
| `lab shell` | 经典命令提示符 |
| `lab mcp` | 供 AI 助手使用 |

`neurolab` 是 `lab` 的完整名称。命令作用于你当前所在的项目；`-w <folder>` 可以选择另一个项目。大多数命令支持 `--json`，便于在脚本中使用。

</details>

<details>
<summary><b>开发与发布</b></summary>

<br>

```bash
git clone https://github.com/amirhaghani-brain/neuro-lab.git
cd neuro-lab
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

测试会把引擎与精确解进行比较；如果装有 Brian 2 和 Neo，也会与它们比较。没有安装任何框架时，测试同样能通过。

`python tools/appimage/build.py` 用来生成 AppImage。它用到的每个下载文件都列有名称，并用校验和核对。

版本号在 `src/neurolab/__init__.py` 中。修改它，在 `CHANGELOG.md` 中添加一条记录，然后推送一个标签，例如 `v0.5.0`。发布流程会构建软件包、创建 GitHub 发布版本，并在不保存密码的情况下发布到 PyPI。

</details>

## 许可证

MIT，见 [LICENSE](https://github.com/amirhaghani-brain/neuro-lab/blob/main/LICENSE)。大脑解剖数据有自己的条款和作者：[SOURCES.md](https://github.com/amirhaghani-brain/neuro-lab/blob/main/src/neurolab/data/SOURCES.md)。
