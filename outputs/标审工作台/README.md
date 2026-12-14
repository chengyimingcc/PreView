# 预审

运行 `./start.sh`，打开 [本机工作台](http://127.0.0.1:8765)。

- Python 3.10 或更新版本。首次运行会在项目下建立虚拟环境并安装 `requirements.txt`。
- `examples/` 提供虚构招标文件和响应稿。可通过浏览器提交，或在测试库下运行 `.venv/bin/python smoke.py http://127.0.0.1:8765`。
- 启动、主要功能、可选集成环境变量与已验收边界见随附的《标审开发实现.md》。

## v4.2 离线复验

在已安装依赖的环境中，从项目目录执行以下命令。

```sh
python -B -m unittest test_v4_fixes test_v42
python -B eval_harness.py examples/eval_dataset.json
```

有上版压缩包时，可运行 `python -B compare_baseline.py --baseline ../标审工作台-v4.1.zip --candidate .` 做两版对照。评测数据为合成样例。

新分析将预算与最高限价、投标截止与开标时间分开显示。遇到同一范围内的字段冲突、合同条件不明确或排期存在手工日期冲突时，请查看待核提示。业绩估分中的待核项不能视为已得分。版本更新不会自动重算历史报告。
