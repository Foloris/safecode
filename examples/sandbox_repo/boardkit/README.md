# boardkit — 迷你看板 Todo 服务

纯 Python 标准库实现的多看板任务管理工具。支持多看板、多列、任务卡片的增删改查，JSON 文件持久化，以及命令行入口。

## 安装

无需安装第三方依赖。Python 3.8+ 即可。

## 数据文件

默认存储在运行目录下的 `boardkit_data.json`。可通过 `--data-file` 选项指定其他路径。

## 命令示例

```bash
# 初始化数据文件
python -m boardkit.cli init

# 创建看板
python -m boardkit.cli board create --name "我的看板"

# 列出看板
python -m boardkit.cli board list

# 添加列
python -m boardkit.cli column add --board <board_id> --name "待办"
python -m boardkit.cli column add --board <board_id> --name "进行中"
python -m boardkit.cli column add --board <board_id> --name "已完成"

# 添加卡片
python -m boardkit.cli card add --board <board_id> --column <col_id> --title "任务1" --body "详情"
python -m boardkit.cli card add --board <board_id> --column <col_id> --title "任务2"

# 移动卡片（跨列）
python -m boardkit.cli card move --board <board_id> --card <card_id> --to-column <target_col_id>

# 移动卡片到指定位置
python -m boardkit.cli card move --board <board_id> --card <card_id> --to-column <col_id> --index 0

# 搜索卡片
python -m boardkit.cli card search --board <board_id> --q "任务"

# 导出看板 JSON
python -m boardkit.cli export --board <board_id>
```

## 运行测试

```bash
python -m pytest boardkit/tests/ -v
```

或使用 unittest：

```bash
python -m unittest discover -s boardkit/tests -v
```

## 模块结构

```
boardkit/
  __init__.py        # 包入口
  models.py          # Board / Column / Card 数据模型
  store.py           # JSON 文件持久化（原子写）
  service.py         # 业务逻辑
  cli.py             # 命令行入口
  tests/
    test_models.py   # 模型测试
    test_store.py    # 持久化测试
    test_service.py  # 业务逻辑测试
  README.md
```