# nova-emoji-suggest

Nova 星语输入法（`v1.0.6+`）的**树感知语义 Emoji 联想**插件（Plugin API v2，`type: hook`）。

打中文词（如「开心」「咖啡」「点赞」「一家三口」）时自动在候选树末尾联想对应 Emoji，按数字键直接将「前缀文字 + Emoji」一步上屏，不污染个人词库，兼容自然码 / 小鹤 / 微软 / 搜狗 / 全拼，且与官方 `last-word-alts`、`emoji`（`obq`）插件完全互补。

## 安装方式

1. **从插件中心一键安装**（上架官方市场后）：打开 Nova 菜单 →「插件中心…」→「插件市场」搜索「语义表情联想」安装。
2. **手动安装**：前往本仓库 [Releases](https://github.com/logicrw/nova-emoji-suggest/releases) 下载 `emoji-suggest.novaplugin`，双击或在插件中心点击「导入插件/词库…」。

## 目录结构

```text
nova-emoji-suggest/
├── emoji-suggest/          # 插件源码目录（与插件 ID 同名）
│   ├── manifest.yaml       # 插件清单、声明式设置与文件哈希
│   ├── hook.lua            # Plugin API v2 沙盒钩子实现（UTF-8 字节二分检索）
│   ├── emoji_dict.tsv      # 7,119 条 UTF-8 字节序排序语义词表
│   └── README.md           # 插件中心内展示的中文说明
├── tests/                  # 端到端实测与沙盒限额测试
├── dist/                   # 打包生成的 emoji-suggest.novaplugin（发布附件）
└── LICENSE                 # GPL-3.0
```

## 本地验证与打包

需要 [nova-plugins](https://github.com/nova-ime/nova-plugins) 的 `scripts/novaplugin.py` 和 `scripts/nova_quanpin.txt`：

```bash
python3 /path/to/novaplugin.py seal emoji-suggest
python3 /path/to/novaplugin.py check emoji-suggest --quanpin /path/to/nova_quanpin.txt
python3 /path/to/novaplugin.py pack emoji-suggest dist/emoji-suggest.novaplugin --quanpin /path/to/nova_quanpin.txt
```

## 许可与致谢

- 代码与整合词表以 **GPL-3.0** 协议开源。
- 词表数据整理自 [rime-ice](https://github.com/iDvel/rime-ice)（GPL-3.0）与 [rime-wanxiang](https://github.com/amzxyz/rime-wanxiang)（CC-BY-4.0）。
