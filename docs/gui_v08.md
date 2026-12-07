# v0.8 三端交互界面与运行稳定性

> 现行三端运行层设计及历史演进。v0.8 已完成本机三端 GUI 与完整回放数量验收；后续 v0.9 优化订阅端布局，v1.0.1 已完成 EXE 构建和启动专项测试。当前运行及验收请以 [发布手册](release_v10.md) 和 [需求追踪](requirements.md) 为准。

## 版本定位

v0.8 基于 v0.7.3 分析功能更新三个 GUI 入口，新增公共连接/运行管理和 Qt 交互式绘图；
不改变消息格式、Topic、QoS、数据文件解析、SQLite 表结构和预测模型。
保留 common/gui_v04.py 以及 v0.7.3 分析端回退入口。

## 功能

v0.9 在同一运行层上优化订阅端绘图区、可滚动布局、全图复位及日志展开/收起；v1.0 系列增加统一启动器。

- 发布端：数据概览、前200条预览、后台文件读取、逐条 QoS 1 确认、
  暂停/恢复、停止与确认进度；未确认的在途消息可能已经到达 Broker。
- 订阅端：每个参数最多缓存最近接收的2000个不同观测时间，
  选择200/500/1000/2000点显示；按源时间排序，保留缺失断点。
  缓存内重复记录保留首次值；已淘汰的时间戳不再保证去重。
  计数和清空仅作用于显示缓存，不修改分析端数据库。
- 分析端：日期日历选择、统计概览、完整案例相关性、模型评价、
  滚动单步/24小时/未来预测；所有计算沿用 v0.7.3 核心，数据处理、拟合、
  导出任务在单一后台线程执行，主线程按定时器轮询结果。
- 三端统一色彩、分区、表格与按钮；使用 QWidget + QPainter 绘制曲线、
  区间及散点，不使用 PyQtGraph 的 QGraphicsScene。
  滚轮或按钮缩放实际横轴范围，鼠标拖动平移、悬停显示最近有效观测点，
  双击或复位按钮恢复全范围；纵轴随可见数据自动调整。
- 图表交互不改变用于统计或预测的数据集。源时钟未提供时区，气压直接使用
  合同规定的 hPa；不作基于数量级的自动换算。

## 生命周期与连接

Paho 回调只处理普通 Python 数据和 SQLite 写入，不访问 Qt 控件或发送 Qt 信号。
GUI 定时轮询连接状态和任务结果，订阅端根据缓存状态更新绘图。
断开连接时先解除活动客户端引用，再断开并停止 Paho 网络线程；
关闭窗口时先结束任务，再停止定时器、MQTT 和线程池。
发布任务可协作停止；数据读取、分析或导出完成后关闭窗口。
不再使用名为 disconnect 或 metric 的应用级方法/控件，避免遮蔽 Qt 接口。
此修改针对已观察到的风险点；旧订阅端退出异常的确切根因尚未证实。

MQTT clean-session 的在线 QoS 1 不保证断线期间的数据补齐；
分析端存储唯一约束不变。需要独立确认 Broker ACK 和分析端数据库写入。
匿名本机 Broker 配置不用于公网部署。连接断开时尝试重连；
进行中的发布任务失败或停止后，需手动重新开始回放。

## 安装与验收

Windows CMD，仓库根目录，已激活 `.venv`。
当前源码已经集成 v0.8/v0.9 GUI；无需创建旧分支或覆盖历史增量。关闭旧窗口后执行下列测试。不要覆盖或删除本地数据库、数据目录。

```cmd
python -m pip check
python -m unittest discover -s tests -p test_analysis_v07.py -v
python -m unittest discover -s tests -p test_gui_v08_core.py -v
python -X faulthandler -u -m scripts.smoke_gui_v08
echo %ERRORLEVEL%
```

v0.8 历史离线回归为28项；当前全量结果见 [维护记录](maintenance_v102.md)。GUI 专项仍需在 Windows 实机复测。
若缺少 SciPy 或其他已声明依赖，使用 `python -m pip install -r requirements.txt`；
已有正常环境无需重装。

GUI smoke 分三个进程，分别用合成数据测试发布端加载、订阅端渲染、分析端后台查询、
模型预测、图表与日期筛选、历史导出及正常关闭，不连接 Broker，不写正式数据库。
输出 runtime/gui_smoke_v08.txt；任何 FAIL 均需排查后再合并。
`python -m scripts.smoke_gui_v08 --offscreen` 仅作对照。

实际启动（三个独立终端，分别激活 `.venv`）：

```cmd
python -m publisher.gui
python -m subscriber.gui
python -m analysis.gui
```

分析端可离线运行。在线联调时先启动 Broker，然后连接订阅端和分析端，再启动发布端。
建议先使用独立测试环境的合成数据进行在线联调，避免向正式数据库写入额外记录。
使用原课程数据时可在已有数据库上回放并核验去重：

```cmd
python -m scripts.verify_storage --expect 24666
```

该核验不能证明本次回放的新增消息全部接收（已有库可能早已包含记录）。
正式的端到端完整性测试应在隔离测试数据库上进行。

### 回退与旧实验

```cmd
python -m analysis.gui_v073
python -m scripts.smoke_analysis_v07
python -m analysis.v07_cli
```

v0.7.3 fallback 保留原 Agg 界面，v0.7 smoke 脚本现明确针对该回退入口。
新 GUI 的导出位于 results/analysis_v08/；原 v0.7 CLI 输出路径及格式不变。
回退其他 GUI 使用 Git 中的 v0.7.3 集成基线，不需要删除数据库。

## 提交边界

v0.8 本机 GUI、完整回放数量和退出验收已有实机记录；v1.0.2 仍需执行新版窗口及业务回归，跨主机通信尚待实机验收。
源码、依赖、README、测试、文档可以提交；禁止上传 data/raw、runtime、results、
诊断日志、学生信息与本地认证材料。以实际验收记录为准，不将历史通过结果直接套用到新版。
