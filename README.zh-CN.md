# CodeForgia

[English](README.md) · [执行协议](plugins/codeforgia/GUIDE.md) · [MIT 许可证](LICENSE)

独立本地 Codex 插件，与旧版 Code Factory 并存。使用 GPT-6.3 Astra 和按角色分配的推理档位。插件负责调度，Python 引擎负责验证和集成。首次运行需要 Git、uv 和受 uv 管理的 Python 3.12 以上版本。

## 使用

在 Codex 中选择 CodeForgia，并描述需要处理的仓库和任务。例如“用 CodeForgia 给订单模块补上负数校验，保留已有行为，完成独立审查和验收，停在本地集成分支”。

| 入口 | 作用 |
| --- | --- |
| forge-run | 验证计划、拆分工作树、实现、仲裁、审查、验收、集成 |
| forge-harden | 根据已有项目约束准备可信策略 |
| forge-audit | 只读审计，复核反例 |
| forge-ratchet | 根据失败历史提议回归检查 |

主对话的模型和档位由宿主决定。技能指导新代理使用指定模型和档位。forgia agent 通过 codex exec 显式传入模型和档位，每次只运行当前分配的一个角色。使用原生分派时，无需再运行同一任务的 CLI 代理。

## 工程仲裁

Resolution Engineer 在轻微超限、停滞、反复回退或多轮审查冲突时介入。它可以提出具体修复、仲裁冲突、在原有范围内重新安排步骤，或申请单次例外。默认最多介入两次。权限、密钥、测试和验收不能豁免。

[示例策略](examples/policy.toml) 显式启用 1% 且最多 20 加权行的裁量。默认策略关闭例外。预算 1200、实测 1201 时，只能为审查过的那一版申请多出的 1 行。复核者必须独立说明必要性。补丁改变会使批准失效。任务显式指定的行数上限始终是硬限制。

## 本地安装与验证

安装后请保留克隆的仓库，Codex 将其作为本地插件市场来源。运行前请检查目标仓库及命令是否可信。

```bash
git clone https://github.com/Polaris-YC/codeforgia.git
cd codeforgia
uv sync --managed-python
uv run python -B -m unittest discover -s tests -v
uv run ruff check
uv run python scripts/package.py
codex plugin marketplace add "$PWD"
codex plugin add codeforgia@codeforgia-local
codex plugin list -m codeforgia-local --json
plugins/codeforgia/bin/forgia plan examples/plan.json --policy examples/policy.toml
```

[完整协议](plugins/codeforgia/GUIDE.md) 描述任务输入、状态文件、命令与恢复方式。工作流基于已提交 HEAD，在独立工作树中暂存变更，只创建本地 codex/forgia-* 分支。保留工作树与报告供核查。未提交的用户文件不会自动带入。项目命令会在本机运行，工作树不能隔离外部副作用。

## 真实模型验证

可选命令 `uv run python -B scripts/live_fixture.py plugins/codeforgia/bin/forgia` 会消耗 Codex 额度。在一次性仓库中生成恰好 1201 行的数据文件，以 1200 行为预算，依次调用真实工程、仲裁、审查、验收代理。脚本检查合并结果和原始分支，退出时自动清理测试夹具。常规单元测试不调用模型。

## 兼容性

CodeForgia 沿用四个 `forge-*` 技能。随插件提供的命令为 `plugins/codeforgia/bin/forgia`。新项目建议将策略放在 `.forgia/policy.toml`。已有的 `.code-factory/v2.toml` 可以通过 `--policy` 继续使用。新运行记录保存在 Git 公共目录下的 `forgia/` 中，已有记录可以按原路径读取。

以新格式读取显式策略。旧版 factory.toml 不会被隐式加载或改写。迁移时应核对预算、受保护路径、测试命令、架构规则和不支持的设置。路径使用字面文件或目录。继承旧项目的 MIT 授权，复用了 Python AST 架构检查与密钥检测逻辑。其余执行与仲裁逻辑为新实现。
