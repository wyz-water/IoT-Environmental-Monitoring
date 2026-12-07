# 小组协作规范

`main` 保持交付基线，`develop` 用于集成修订；
`feature/broker`、`feature/publisher`、`feature/subscriber`、`feature/analysis`
为四个长期角色分支。基线 8a04bad 的最后已知远程快照中六分支一致。
完成任务后通过 PR 合并 `develop`，再经集成验证发布至 `main`。
历史短期分支可在确认无独有提交、组员同意后删除，已合并历史仍保留。

## 日常操作

开始前 `git fetch --prune origin`，确认本地工作区和远程状态。
保留尚未合并的成员工作，禁止强推共享分支。
公共协议、数据库或运行机制修改需先协调。提交前运行适用测试及 `git diff --cached --check`，
显式暂存本次相关文件，避免一次性加入运行产物。示例：
`docs: align repository documentation`、`fix(data): reject boolean observations`。

文档须区分历史实验与当前实现、离线测试与 Windows 实机结果，
不得提前写入未经验证的测试结论。运行环境记录见 [依赖复现](environment_v102.md)。
原始数据、账号密码、运行数据库、个人信息、EXE/ZIP/RAR、实验明细不公开。
最终个人分工与贡献按实际记录填写，不以分支数量直接评价贡献。
