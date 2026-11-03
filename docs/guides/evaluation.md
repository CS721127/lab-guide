# 评测与复现指南

## 数据来源与冻结

`evals/dataset/`包含12个自主编写的文件处理算法家族，每家族5个代码状态，共60例。开发6家族30例、验证2家族10例、测试4家族20例。每家族4个需修正变体和1个正确边界状态，所有变体与参考实现整体留在同一集合。

共同代码限标准文件打开/关闭样板；不同集合的算法任务不同。清单保存源码和内容SHA-256，测试验证每个家族只属于一个集合、参考哈希不同和文件未变。哈希检查不能证明没有语义近似泄漏；发表正式对照前还需独立人工检查家族设计。

期望输出来自独立Python oracle，使用正则、排序、集合、zip、groupby等不同实现方法，不读取C参考代码。手算边界测试先发现了词数正则转义错误，修正并重新生成候选清单后才冻结。60例真实容器回归全部符合预期，原始结果在 corpus-validation-2026-11-01.json；其中编译失败同样保留。

```sh
.venv/bin/python -m pytest -q evals/test_dataset.py
PYTHONPATH=services/api/src .venv/bin/python evals/validate_corpus.py
```

不要在模型实验后直接重新运行 dataset_build.py 改写冻结数据。需要修改时新建数据版本和实验名，保留旧清单及结果。

## B0–B3提示对照原型

| 配置 | 提供给模型的内容 |
| --- | --- |
| B0 | 任务和当前代码 |
| B1 | B0加同一版本资料的BM25检索 |
| B2 | B1加真实公开编译/测试结果 |
| B3 | B2加可恢复检查点、观察历史及独立验收布尔状态 |

各配置固定主模型、temperature=0.3、每次试验1个模型请求。旧B0默认2048输出token；11月3日小批次显式使用4096，不能与旧批次合并比较。隐藏用例、参考代码、错误标签不进入模型输入。原型使用同一确定性证据准备流程，**不是完整产品的自主工具选择、多轮学生修正或学习收益实验**；正式系统任务完成对照仍需另行收集完整交互。

```sh
PYTHONPATH=services/api/src .venv/bin/python evals/run_ablation.py --dry-run
PYTHONPATH=services/api/src .venv/bin/python evals/run_ablation.py
PYTHONPATH=services/api/src .venv/bin/python evals/summarize.py docs/reports/development-baseline-2026-11-01.json
```

默认只跑开发集前10例B0、1次。每个回合记录可见回答、耗时、token、有限动作与失败。相同实验名和清单可恢复，已记录的失败不会偷偷重试或删掉。模型请求仍进入主库的统一200次开发预算，不能用测试库另开计数绕过额度。

11月3日固定开发子集可按以下命令复现/恢复。已有记录不会再次请求；若要刻意复测，使用新实验名并解释实现和配置变化，不删旧失败。

```sh
PYTHONPATH=services/api/src .venv/bin/python evals/run_ablation.py --name development-ablation-2026-11-03 --case-ids line_count-1 line_count-5 word_count-2 word_count-5 --profiles B0 B1 B2 B3 --max-tokens 4096
PYTHONPATH=services/api/src .venv/bin/python evals/summarize.py docs/reports/development-ablation-2026-11-03.json
```

教师页面“开发实验对照”使用同一确定性统计函数，只读取固定报告汇总，显示失败分母和未知质量，不向模型再发请求。完整产品10例与修复后3例另见reports/model-experiments-2026-11-03.md。

完整测试20例×4配置×3次至少240次模型请求，超过当前200次/日自设上限，预检查会拒绝超预算计划。真实完成实验前，不给B1–B3补假数据，不声称已经达到诊断正确率、完成率或学习增益。

格式与引用ID检查只验证协议，不验证引文确实支持结论。人工量表建议分别评：诊断证据一致性、概念正确性、下一步可执行性、引用支持度、是否泄露完整答案、是否虚称运行。评分者应看独立grader结果，且不知系统配置；不确定保留“不确定”。`quality_score`与`diagnosis_correct`默认空，等待真实评阅。

家族是统计单位。汇总保留所有失败分母、家族原始比率、token与中位延迟；少量家族不制造可靠置信区间。完整重复完成后再进行按家族bootstrap。供应商未返回费用账单，金额记未知，不能用token捏造“零成本”。
