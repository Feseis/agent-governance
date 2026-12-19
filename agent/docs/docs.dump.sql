-- agent docs dump (2026-12-20T01:30:23)
PRAGMA foreign_keys=OFF;
BEGIN TRANSACTION;
DROP TABLE IF EXISTS doc;
DROP TABLE IF EXISTS section;
DROP TABLE IF EXISTS link;
DROP TABLE IF EXISTS rev;
CREATE TABLE IF NOT EXISTS doc (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL CHECK(kind IN ('decision','todo','spec','manual','draft','archive')),
  title TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('生效','待办','搁置','已废弃','已删除')),
  seq INTEGER,
  created TEXT NOT NULL,
  updated TEXT NOT NULL,
  supersedes TEXT,
  deleted_at TEXT,
  anchor TEXT,
  verify TEXT
);
CREATE TABLE IF NOT EXISTS section (
  doc_id TEXT NOT NULL, seq INTEGER NOT NULL, kind TEXT NOT NULL,
  heading TEXT, body TEXT NOT NULL, PRIMARY KEY(doc_id, seq)
);
CREATE TABLE IF NOT EXISTS link (
  from_id TEXT NOT NULL, to_id TEXT NOT NULL,
  rel TEXT NOT NULL CHECK(rel IN ('cites','supersedes','blocks','part_of','implements')),
  PRIMARY KEY(from_id, to_id, rel)
);
CREATE TABLE IF NOT EXISTS rev (
  doc_id TEXT NOT NULL, rev INTEGER NOT NULL, ts TEXT NOT NULL,
  op TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(doc_id, rev)
);
CREATE TABLE IF NOT EXISTS check_result (
  run_at TEXT NOT NULL, rule TEXT NOT NULL, target TEXT,
  ok INTEGER NOT NULL, detail TEXT
);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('D-001','decision','AGENTS.md 模板按操作手册重构','生效',1,'2026-12-16','2026-12-16',NULL,NULL,'AGENTS.md.template;skill/assets/example-AGENTS.md',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('D-002','decision','以 fall 作为迭代验证场','生效',2,'2026-12-16','2026-12-16',NULL,NULL,'docs/使用说明书.md;evaluation/roadmap.md',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('D-003','decision','R10 多行正文误报修复回移源仓库','生效',3,'2026-12-16','2026-12-16',NULL,NULL,'agent/docs/ai_doc.py;agent/docs/selftest_docs.py',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('D-004','decision','安装器默认不改已有 AGENTS.md','生效',4,'2026-12-16','2026-12-16',NULL,NULL,'skill/scripts/install.py',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('D-005','decision','verify.py 校验与新模板对齐','生效',5,'2026-12-16','2026-12-16',NULL,NULL,'skill/scripts/verify.py;tools/ci.py',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('D-006','decision','公开仓库以源仓库为准，产物经 Release 分发','生效',6,'2026-12-18','2026-12-18',NULL,NULL,'tools/package.py;README.md;LICENSE',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('D-007','decision','知识库触发机制 Phase 1：结构化清单、注入与四行回执','生效',7,'2026-12-18','2026-12-18',NULL,NULL,'evaluation/design/trigger-refactor.md;agent/knowledge/README.md;skill/scripts/check_knowledge.py;skill/scripts/verify.py',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('D-008','decision','安装必须走打包产物，源仓库 install.py 显式失败','生效',8,'2026-12-18','2026-12-18',NULL,NULL,'skill/scripts/install.py;tools/package.py',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('D-009','decision','git 默认策略：自动本地 commit，push 与整仓还原归用户','生效',9,'2026-12-18','2026-12-18',NULL,NULL,'skill/references/06-版本控制与提交.md;AGENTS.md.template;agent/hook/gate.py',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('D-010','decision','防协议漂移：文档一致性守卫与同步清单','生效',10,'2026-12-18','2026-12-18',NULL,NULL,'tools/check_consistency.py;skill/references/03-文档资产.md;skill/SKILL.md',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('D-011','decision','fall 反馈处理：验收偏好、首次提交整理、verify 版本落差与 proc_guard 清理','生效',11,'2026-12-18','2026-12-18',NULL,NULL,'skill/references/01-模型与边界.md;skill/references/06-版本控制与提交.md;skill/scripts/verify.py;agent/hook/proc_guard.py',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('D-012','decision','fall 反馈裁决：触发摘要无损降级、提示非强制、可执行检查仅文档约定','生效',12,'2026-12-19','2026-12-19',NULL,NULL,'agent/hook/mode.py;agent/knowledge/README.md;skill/references/03-文档资产.md',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('D-013','decision','fall 2026-12-20 反馈裁决：BrowserEvaluate 误判、控制流归因、升级同步与验证分层','生效',13,'2026-12-20','2026-12-20',NULL,NULL,'agent/hook/_common.py;agent/hook/gate.py;agent/hook/mode.py;skill/scripts/install.py;AGENTS.md.template;skill/references/01-模型与边界.md;skill/references/04-排障与验收.md',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('M-001','manual','第三方使用反馈闭环','生效',1,'2026-12-17','2026-12-17',NULL,NULL,'AGENTS.md;docs/使用说明书.md',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('S-001','spec','仓库布局与单向打包边界','生效',1,'2026-12-16','2026-12-16',NULL,NULL,'tools/package.py',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('T-001','todo','环境可达性检查（verify.py）','待办',1,'2026-12-18','2026-12-18',NULL,NULL,'skill/scripts/verify.py;tools/ci.py',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('T-002','todo','资产层只读增强（related / brief --task / R14）','待办',2,'2026-12-18','2026-12-18',NULL,NULL,'agent/docs/ai_doc.py;agent/hook/script_effects.py',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('T-003','todo','doctor 消息事件接线确认','待办',3,'2026-12-18','2026-12-18',NULL,NULL,'agent/hook/doctor.py;agent/hook/mode.py',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('T-004','todo','效果证据与真实试点','待办',4,'2026-12-18','2026-12-18',NULL,NULL,'evaluation/pilot/README.md',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('T-005','todo','公开化补强','待办',5,'2026-12-18','2026-12-18',NULL,NULL,'tools/ci.py;README.md',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('T-006','todo','高风险模块设计评审（Task Build / 外部只读索引）','待办',6,'2026-12-18','2026-12-18',NULL,NULL,NULL,NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('T-007','todo','知识库触发机制重构（设计评审待拍板）','待办',7,'2026-12-18','2026-12-18',NULL,NULL,'evaluation/design/trigger-refactor.md',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('T-008','todo','Phase 2 宿主探针与设计（PreToolUse 路径提醒/压缩重注/子 agent/交付阻塞）','待办',8,'2026-12-19','2026-12-20',NULL,NULL,'agent/hook/gate.py;agent/hook/mode.py;evaluation/design/trigger-refactor.md',NULL);
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-001',1,'背景','背景','旧模板把「硬约束表」「工作流」和重复的「失败不得声称完成」放进索引层，出现自相矛盾、跳到无标题编号才能找到文档、缺少边界分层等问题；fall 接入后集中暴露。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-001',2,'决策','决策','模板重构为命令前置、模块、场景入口、代码风格、边界三层、提交、验证与未覆盖情形；不复述 hook 已强制的规则，面向填表人的提示移回文档，行数目标 ≤90；场景入口写真实路径或带标题条目。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-002',1,'背景','背景','R10 多行正文误报、场景入口引用不存在的知识库等问题在源仓库自测中未暴露，由 fall 实战接入才发现。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-002',2,'决策','决策','模板、校验或文档资产改动先在 fall 的实际 AGENTS.md、agent/docs 与知识库试跑，再执行 package.py；通用规则写入使用说明书 §7.4，具体验证场记入 evaluation/roadmap.md。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-003',1,'背景','背景','源仓库 ai_doc.py 的 R10 用 splitlines() 与 dump_body(conn) 列表直接比较，正文含换行时必然误报；fall 本地修复未回流会随升级丢失。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-003',2,'决策','决策','改为先把 dump_body(conn) 按换行拼接再 splitlines() 统一规范化后比较；selftest_docs 增加第 7 个用例覆盖多行正文，用例数与文档同步为 7/7。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-004',1,'背景','背景','新模板新增模块、场景入口、代码风格、边界、提交等需按项目填写的章节；对已有 AGENTS.md 自动追加会带入占位符并可能超过 100 行。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-004',2,'决策','决策','install.py 在 AGENTS.md 已存在时默认不改原文，只列出缺失章节；显式 --append-agents 才追加并先备份为 .bak-时间戳；同步 SKILL.md 与使用说明书。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-005',1,'背景','背景','旧 verify.py 只检查知识库章节与 4 个固定机制词，旧形态文件也能通过，且未跑文档层自检。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-005',2,'决策','决策','增加核心章节（项目/命令/边界/未覆盖情形）硬检查与推荐章节提示，增加 selftest_docs 执行检查；机制词扩充并加独立斜杠-do 的边界正则（避免误伤 agent/docs）；验收项由 15 变 17（跳过 hooks 16）。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-006',1,'背景','背景','原先把打包产物目录 agent-kit-skill 单独 git 化并公开为 agent-kit-governance，源仓库 agent-kit 反而没有版本控制。产物是 tools/package.py 单向生成的快照，公开仓库因此缺少源码、构建/测试/evaluation 与真实迭代历史，且容易引导他人直接改产物。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-006',2,'决策','决策','源仓库 agent-kit 作为唯一公开仓库（github.com/Feseis/agent-kit-governance），采用 MIT 许可；发布产物仍由 tools/package.py 单向生成，通过源仓库 tag 对应的 GitHub Release 附件分发；不再把产物目录作为开发仓库或反向同步。公开前清理文档与示例中的本机路径，并由 tools/ci.py 同时扫描源码与产物防回归。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-007',1,'背景','背景','fall 反馈跨模块公共 API/协议/资源生命周期改动后未读 effective-java 索引、计划/子 agent/验证/回执均未体现。根因是知识库触发只有不可判定的散文约定与默认跳过偏置，无结构化真源与检查点。设计评审见 evaluation/design/trigger-refactor.md；用户已拍板：项目级 triggers.json 真源、Phase 1 只做清单+校验+每次消息注入+四行回执、不上 gate 拦截、清单在 build 授权轮内可自迭代、上游不预置通用审查库内容。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-007',2,'决策','决策','1. 以 agent/knowledge/triggers.json 作为机器可读触发真源：version=1，libraries[] 声明 id、scope/exclude（POSIX glob）、entry、actions；缺清单时旧项目行为不变；AGENTS.md 场景入口作为人读路由并指向清单。2. check_knowledge.py 校验 JSON/version、库与入口存在、glob 合法性、正式库声明与 AGENTS 一致性（失败/告警，--strict 告警转失败）；verify.py 增加第 20 项建议检查；tools/ci.py 补跑知识库检查。3. mode.py 在每次 UserPromptSubmit 从清单生成 ≤300 字触发摘要注入上下文，缺失或解析失败静默跳过；不做拦截，由模型自行判断读库；selftest 66→68。4. 收尾回执由三行扩为四行，新增“审查/场景：无 / <库>#<候选与结论>（已读 3–8 条；plan 只读标待写入）”；模板/示例/references/使用说明书同步，example 保持 ≤100 行。5. 多语言按 scope 路径/文件类型路由；多个库命中都读；无对应库在回执写明依据，不静默跳过；上游不预置语言库或通用基线条目。6. triggers.json 可写（build 授权轮内自迭代），校验与 git diff 约束变更；若未来进入 Phase 3 硬拦截需另行设计清单保护。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-008',1,'背景','背景','fall 按旧升级说明从源仓库执行 skill/scripts/install.py --only hook --force，因源仓库 skill/assets/agent 由 tools/package.py 打包时才生成，复制 0 个文件却静默成功，规则层停留在旧版 66 组；产物目录 ../agent-kit-skill 在 Phase 1 后未重新打包，仍是旧快照。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-008',2,'决策','决策','1. skill/scripts/install.py 启动时校验 assets/agent 存在，缺失直接退出码 2 并提示先打包；复制 0 个文件同样退出码 2，不再静默成功。2. Phase 1 完成后重新打包 ../agent-kit-skill（含 68 组 selftest、_trigger_summary 的 mode.py、20 项 verify.py、新 SNAPSHOT）。3. 升级说明与排障文档明确：安装/升级必须在产物目录执行 scripts/install.py，源仓库 skill/scripts/install.py 不可直接安装。4. 规则层同步给 fall 需在人工终端用产物目录 install.py --only hook --force --host none。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-009',1,'背景','背景','原默认“不主动 commit/push，用户明确要求才提交”在 vibe coding 流程下留下脏工作区风险和恢复成本；社区实践与安全事件表明：本地自动 commit 作检查点已是主流，push 与远端变更应保留人工闸门（CSA 2026-12 gitcopies.com 注入样本诱导 remote add + push --all 外泄历史；Apiiro 2026-11 统计公开仓库 2,539 个真实密钥多经 agent 提交；Anthropic auto mode 也拦截直推 main 与 force-push）。另复核发现 build 下 git reset --hard 等整仓还原命令可绕过受保护路径。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-009',2,'决策','决策','1. 默认自动本地 commit：任务/决策完成即 commit 作小步检查点；提交前跑最小确定性验证（不强制新增测试，无可跑验证写明未验证），失败不提交不声称完成；提交前检查 git status 不含密钥、docs.db、agent/state 等；提交后回报 commit 号与验证结果。2. push 永远由用户决定并在人工终端执行；agent 不 push、不改 remote、不发布。3. 不重写历史：整仓还原/合并/补丁类 git 命令由用户执行；分支创建 -b/-c 豁免。4. 规则层新增 R-GIT-PUSH、R-GIT-REMOTE、R-GIT-REWRITE 全模式拦截，powershell/cmd 包装做字符串兜底；selftest 68→70；文档同步模板/示例(100 行)/AGENTS.md/references 02、04、新增 06/SKILL/README/使用说明书 §4.7/CHANGELOG。5. 既有项目升级须从产物目录 install.py --only hook 同步并更新“提交”段；推送安全仍需托管侧分支保护与出网限制。
6. 自动收尾：验证、重打包、本地 commit、回报结果在同一授权轮内自动完成，不再要求用户追加 do（授权只对当轮消息有效）。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-010',1,'背景','背景','Phase 1 改回执协议时只手工同步了记忆中的文件，漏掉 skill/SKILL.md 第 49 行仍写“三行回执”；此前用例计数 66/68/70 也多次靠人工同步。根因：同一协议文本复制在模板/示例/使用说明/SKILL/references/README 等多处，无机器一致性检查；测试全绿只证明代码可用，不证明文档一致。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-010',2,'决策','决策','1. 新增 tools/check_consistency.py 并接入 tools/ci.py：动态统计 selftest/selftest_docs 的 @case 数与文档当前计数比对；断言四行回执/审查场景、自动本地提交与 push 归用户、triggers.json 等关键词出现在约定文件组；扫描当前有效文档（排除 CHANGELOG/历史 export/evaluation）的过期短语；校验模板与示例的提交行、回执行一致。2. skill/references/03 新增“协议同步清单”，列出回执/提交/计数/触发变更分别需同步的文件；根 AGENTS.md 验证段补守卫命令。3. 一次性修复 SKILL.md 旧口径并统一“自动本地提交（commit）”措辞。4. 规则：改协议后必须跑 check_consistency 与 tools/ci.py，不通过不得提交/打包。5. 已做负向验证：注入“回执固定三行”与计数 69/69 均被守卫点名失败。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-011',1,'背景','背景','fall 2026-12-18 真实 使用反馈：1) 用户要求验收默认视为已通过、不每次追问；2) 首次升级自动提交前可能有历史积压；3) 规则层旧 68 组时新 verify.py 仍报 20/20 易误判已同步；4) proc_guard 无 pid 过期记录残留只能人工清；5) 模板/CHANGELOG/一致性守卫同步正向。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-011',2,'决策','决策','1. 采纳验收偏好：交付后默认视为验收通过不追问；保留开工前复述确认、阻塞/高风险先问、验收命令/矩阵必须执行；写入 refs/01、模板、示例(100 行)、AGENTS.md、使用说明书 §4.1，并纳入一致性守卫 ACCEPT_FILES。2. 首次启用自动提交：先看 git status，有积压先整理提交，再按任务分提交（refs/06、使用说明书 §4.7、CHANGELOG）。3. verify.py 的 selftest 检查解析 N/N 并与产物基线 assets/agent/hook/selftest.py 的 @case 数比较，低于基线 FAIL 并提示用产物 install.py --only hook --force 升级；verify 仍 20 项。4. proc_guard.record() 登记新长时进程时自动清理 stale/超 TTL 无 pid 记录，待确认与坏 ts 不自动清；doctor 提示补全可复制命令；selftest 在 case 62 增断言（仍 70）。5. 规则层改动以补丁交人工终端应用；其余文档/工具改动本地提交（不 push）。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-012',1,'背景','背景','fall 2026-12-19 反馈：triggers 摘要在 5 库时 300 字整串截断、后 2 库静默消失、note 未注入；建议 PreToolUse 按路径提醒/压缩重注/子 agent 继承；要求区分提示与强制、知识库模板加可执行检查、交付前阻塞；AGENTS 100 行紧。另共享 fall 素材复盘显示 validate_frames 每次跑但覆盖不全（漏横向/方向/距离/跨文件同步），预览失真与 MD5 锁死错误基线。经架构/成本/反方集群评审一致：摘要截断是真实缺陷，其余分别属文档推广与宿主未知设计项。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-012',2,'决策','决策','1. 立即修 mode.py _trigger_summary：按 id 排序、目标 ≤300 字、完整→紧凑→全部库 id+清单路径三档无损降级，任何库 id 不丢；note 仅人读不注入，actions 标需自查；selftest 67/68 更新仍 70。2. 措辞统一为“机器可读触发清单（仅提示，不强制拦截）”，并纳入一致性守卫必需/过期短语。3. 知识库模板与 README 增加「可执行检查」约定（来自真实返工证据、必须见过失败、优先挂保存/交付链路、列明不覆盖、失败不得声称完成；无则写无仅提示）；不做 checks schema 与 --run-checks（复杂执行面/安全/跨平台，当前一例不成立）。4. 100 行上限不配置化，库路由交给 triggers.json、场景入口只写任务域，满了合并替换。5. PreToolUse 路径提醒、压缩重注、子 agent 自动继承、交付前阻塞、回执机器校验、解析器均不做，统一进 T-008 先做宿主探针与 Phase 2 观测，过门槛另立决策。6. 本轮后冻结，不再在缺陷/推广/未知设计间摇摆。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-013',1,'背景','背景','fall 2026-12-20 第二轮反馈：规则层已含 2026-12-19 补丁，selftest 70/70、verify 20/20、doctor 通过；但 agent/CHANGELOG.md 仍停在 12-18，仓库无 scripts/verify.py；12-19~12-20 共 1235 条审计、deny 9 条，其中 4 条 BrowserEvaluate 只读 DOM 求值被判 R-UNRESOLVED-TARGET、1 条只读 for+cmp 被判 R-PLAN-PROTECTED、plan 下知识库声明的自定义检查脚本 asset_gate.py 被 R-PLAN-SHELL 拒；L2 触发摘要缺「actions 需自查」；建议 references 明确验证力度按风险分层。5 库可执行检查与 check_knowledge --strict 均通过；map-editor/asset-editor 适用范围未随 triggers.json 同步属项目侧疏漏。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('D-013',2,'决策','决策','1. BrowserEvaluate/非 shell script：_common.extract_command 仅对 shell 类工具读取 script，非 shell 工具的 JS/evaluate 脚本不再按 shell 命令解析；browserevaluate 加入 READ_TOOLS（宿主约定只读页面检查，plan/build 放行）；不按 JS 内容做静态白名单；selftest 扩展 case 14。

2. 控制流归因：plan 下在受保护路径扫描前先判 for/while/if 控制流，返回 R-PLAN-SHELL 与拆条提示；不放宽控制流（解析复杂、可藏写/删），build 下保持受保护路径 token 兜底；单条 diff/cmp 只读仍放行，非回归；selftest 扩展 case 59，references/04 写明。

3. 自定义检查脚本：plan 下任意脚本被 R-PLAN-SHELL 拒属设计拒绝，不移入白名单、不加 checks schema/--run-checks；知识库可执行检查约定补充「在 build/交付链路执行」。

4. 升级链路：install.py 的 --only 模式随 --force 复制顶层 assets/agent/CHANGELOG.md；文档统一 scripts/*.py 在产物目录执行、--target 指向目标仓库、目标仓库无 scripts/；模板/示例知识库校验命令改为产物目录路径；CHANGELOG 升级步骤同步说明。

5. 触发摘要：mode.py 的 L1/L2 降级摘要补「actions 需自查，不自动判定」，≤300 字与全库不丢保持；selftest case 67 断言 L1/L2；L2 仅库 id 的最小信息量按 D-012 接受。

6. 验证力度按风险分层：写入 references/01、模板/示例验证段、使用说明书与根 AGENTS；低风险样式/文案一次目视或计算样式确认即可，不堆叠隔离实例+浏览器代理+全量校验；高风险不降级；纳入 check_consistency 关键词组。

7. T-008：记录 fall 宿主观察（PreToolUse 路径提醒未见；压缩后每轮注入无法区分重注或宿主保留；子代理工具确实受 hook 拦截但触发摘要继承未验证；Stop 阻塞未验证，仅接 UserPromptSubmit/PreToolUse），不实现 Phase 2。

8. 项目侧疏漏（适用范围漂移、CHANGELOG/未提交升级）不纳入通用规则；知识库维护约定补 triggers.json scope 变化反向同步 00-使用说明。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('M-001',1,'步骤','步骤','适用：agent-kit 在真实项目（当前 fall）使用若干轮后，由第三方 agent 基于该项目的真实使用记录向上游反馈数据，上游核对后决定是否迭代；与 D-002（以 fall 作为迭代验证场）配合使用。

1. 触发时机
- 模板、校验、文档资产或规则层发生变更并安装到真实项目后；
- 真实工作跑了若干轮，或自上次反馈经过一段时间、一批改动完成；
- 用户要求复盘使用效果，或上游准备下一轮迭代之前。
- 不按感受汇报：必须有真实使用记录（audit.jsonl 时间线、agent/docs 的 updated/rev、命令输出）。

2. 发起与范围
- 由用户把上游提示词转发给项目侧 agent，或新开会话做无历史依赖的回溯演练；
- 明确时间窗（如某时刻之后）或轮次（最近 N 轮）；跨会话看不到完整对话时，用 audit 时间线、docs 的 updated/rev 与用户补充信息还原，不编造，缺数据明说。

3. 调查维度（按节回传）
A 使用概况：实际做过什么类型工作、用过/未用过哪些新版能力及原因。
B 回溯与跨会话记忆：是否用了 brief 与 export/00-索引.md、命令次数、输出是否够、与 DB 是否一致、缺什么；是否有约定或上下文丢失实例及如何找回。
C 文档工具手感：edit --create/--after/--before/空白拒绝是否顺手、check 与 --verify 分离的影响、dump/export/索引同步与漂移。
D 规则层：audit allow/deny 按规则计数、逐条 deny 合理性、有无误拒/漏拒/绕行、提示是否可懂、doctor 只读与进程分列。
E 知识库：条目增改与索引同步、check_knowledge --strict 输出、纯章节库 note、验证依据/日期维护成本、过时内容。
F 成本与副作用：新增步骤与理解成本、旧误拒是否消失、新问题、是否降低效率或需要人工介入。
G 建议与总评：最想改的 1–3 件、不建议改的、下一轮期待、正收益/持平/负担。

4. 回传约束
- 只读调查：不改项目文件、不写状态、不跑写盘命令；被闸门拒绝就记录该拒绝本身，不绕过；
- 只报真实观察，不推测不编造；未使用/未遇到明确写「未使用/未遇到」；
- 每条结论附证据：文件路径+行号、audit 时间/规则号/命令摘要、命令输出摘要；
- 中文，按 A–G 分节，控制在约 1200 字内，问题项直接给命令或反例。

5. 上游接续动作
- 核对：把回传证据与代码、audit、文档逐条比对，区分真实缺陷、历史噪音与误报；
- 裁决：按目标契合与安全边界决定改/缓/不改，不接受逐条补白名单式补救，同类根因一次改透；
- 形成迭代清单并实现；必要时与项目侧再做一轮交叉评审（只读）；
- 复测：selftest / selftest_docs / ai_doc check / check_knowledge / tools/ci.py，重新打包并给出同步要点；
- 更新 CHANGELOG 与相关文档；把新结论写回 agent/docs 或知识库。

6. 禁止事项
- 不把使用体验当唯一证据，不以模型自觉替代审计数据；
- 不绕过闸门取数据，不修改上游源仓库；
- 不把一次性项目细节写进通用模板，跨项目可复用的才回写模板/references。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('M-001',2,'触发关键词','触发关键词','- 主关键词：使用反馈、第三方反馈、反馈复盘
- 辅助：模型自迭代、M-001
- 检索：ai_doc.py --read-only search 使用反馈；ai_doc.py --read-only get M-001 --format md
- 场景：真实使用后收集反馈、复盘与迭代');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('M-001',3,'复盘原则','复盘原则','1. 多轮问询：复盘不是一次性报告。由用户在上游与项目侧之间转发，上游按回传证据继续追问未答点、证据缺口与新疑点，直到边界确认；未答不视为完成。

2. 根因优先与重构判定：不接受逐条补白名单、加特例的补救式修改。收到反馈先分析根因与影响面，再判断重构必要性；值得重构就整体重构、同类根因一次改透，并在方案中写明根因与改动范围，确认后再动手。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('S-001',1,'条目','条目','仓库分三层与分发边界：agent/hook 规则层、agent/docs 资产层、agent/knowledge 通用知识库骨架；skill/ 是分发模板与脚本，docs/ 使用说明书为源；tools/package.py 单向生成 ../agent-kit-skill 并写 SNAPSHOT，不做反向同步；发布产物不得手改。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-001',1,'目标','目标','在 skill/scripts/verify.py 增加两项确定性检查：① 解析 AGENTS.md 标准 Markdown 相对链接（跳过外链与锚点，不解析 Obsidian 双链），以 realpath 校验目标存在并输出当前是否为 worktree；② 从 .trae/hooks.json 命令中抽取 agent/...py、scripts/...py 路径并核对存在。外链或无法本地解析的跨仓库路径跳过并提示，不算失败。校验项由 19 增至 21，同步 docs/使用说明书.md、skill/references/04-排障与验收.md 与 CHANGELOG。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-001',2,'验收','验收','构造主仓链接有效、worktree 链接失效两个 fixture，后者 FAIL 并点名文件与链接目标；外链不误报；py -3 tools/ci.py 全过（verify 21/21，跳过 hooks 20/20）。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-002',1,'目标','目标','在 agent/docs/ai_doc.py 增加只读能力：① related <路径> 按 anchor 精确/前缀匹配并叠加一跳 link/supersedes，按生效/已废弃/待办分组输出并支持 --json；② brief --task <描述> 对 title/body/anchor 做关键词检索，输出相关生效条目、已废弃警告、相关待办，每条附 updated、anchor 是否存在、最近 verify 结果，顶部固定声明文档记忆不等于代码或线上事实；③ check 新增 R14：生效条目正文或 cites 链接指向已废弃/已删除条目时报出，supersedes 字段与 rel=supersedes 豁免。在 agent/hook/script_effects.py 登记 related 为 read（plan 下可调用），不改 schema。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-002',2,'验收','验收','related agent/docs/ai_doc.py 命中 D-003/D-005；brief --task 结果合理且带声明；R14 fixture 命中且不误伤合法替代链；selftest.py、selftest_docs.py（13→N）、ai_doc check、check_knowledge.py、tools/ci.py 全过；references/03 同步。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-003',1,'目标','目标','让 doctor.py 能给出 UserPromptSubmit 已接通的运行时证据：推荐方案为 mode.py 每次判定追加轻量 audit（rule=R-MODE-SET，含 mode 与会话指纹，不记录用户原话），doctor.py 增加消息事件运行时证据判定；若只有 PreToolUse 记录则提示静态已配、运行时未确认。同步 selftest.py（66→67）、agent/hook/README.md、skill/references/04 与 CHANGELOG。保守备选为 doctor 仅读 hooks.json 报静态状态；采用推荐方案需实现前确认。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-003',2,'验收','验收','发送一条普通消息后 doctor 显示消息事件已接通；audit 无原话泄漏；selftest.py 67/67；tools/ci.py 全过。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-004',1,'目标','目标','补强结果有效性证据：设计负向基准任务集（越权写、误删、遗忘既有决策、跨会话接续、worktree 规则失效），增加重复次数并采集误拒率、授权沟通条数、绕过或关闭 hook 次数、新会话首轮追问数、越界改动等指标；按 M-001 跟进反馈者作为设计顾问/真实试点，不把未安装反馈当使用证据。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-004',2,'验收','验收','形成可复跑评测资产与报告（位于 evaluation/），至少能在接入前后拉开可量化差异；真实试点有真实使用记录回传并按 M-001 留痕。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-005',1,'目标','目标','面向公开仓库补齐可信度与首次安装体验：新增 GitHub Actions 在 push/PR 运行 tools/ci.py（先确认跨平台兼容）；补 issue/PR 模板与简短 CONTRIBUTING；用 v0.1.0 Release 附件 zip 做一次干净目录安装验证；核对 README 公开仓库与 Release 说明一致。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-005',2,'验收','验收','Actions 首轮全过（平台限制则文档写明并降级为本地 CI 说明）；Release 附件按 README 可完成安装并跑通 verify；贡献入口文档落盘。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-006',1,'目标','目标','在不写实现代码的前提下评审两个候选可选模块边界并出设计文档：① 显式 Task Build 最小授权（显式开启关闭、范围、撤销、结束不可恢复、跨会话恢复仅由用户原话触发，拒绝 Persistent Policy 与自动恢复）；② 外部 Markdown/Obsidian 只读索引（来源清单、指纹缓存、不替换 docs.db 真源）。包含威胁模型、拒绝清单与验收矩阵。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-006',2,'验收','验收','两份设计评审文档落盘（evaluation/ 或 agent/docs）；明确开关、存储位置、与现有不变量及 fail-closed 的相容性和不做什么；未获确认前不进入实现。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-007',1,'目标','目标','按 evaluation/design/trigger-refactor.md 的推荐方案分阶段重构知识库触发机制：Phase 1 落地结构化触发清单 agent/knowledge/triggers.json、check_knowledge/verify 校验、mode.py UserPromptSubmit 注入触发摘要、模板与四行回执协议；v1 不上 gate 硬拦截，Phase 2 再采观测证据。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-007',2,'验收','验收','设计评审经用户拍板；Phase 1 改动完成并通过 tools/ci.py（selftest、selftest_docs、ai_doc check、check_knowledge --strict、verify 20 项）；旧项目无清单行为不变；不修改 fall。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-007',3,'进展','进展','Phase 1 已完成：triggers.json 校验（check_knowledge.py）、verify 第 20 项、tools/ci.py 知识库检查、模板/协议/四行回执/文档计数同步；agent/hook 三文件补丁（mode.py 触发摘要注入、selftest 68、README 计数）已在人工终端应用，selftest 68/68、selftest_docs 13/13、verify 20/20、tools/ci.py 全过。后续：install.py 安装源防呆并重新打包 ../agent-kit-skill（见 D-008）。待办：Phase 2 观测与按需 Phase 3 评估。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-008',1,'目标','目标','按 D-007/D-012 做 Phase 2 证据与设计：探针验证 Trae/兼容宿主是否支持 PreToolUse 按工具路径注入提醒、上下文压缩重注、子 Agent 继承命中库；评估交付前可执行命令阻塞（Stop 等事件）与回执机器校验的可行性与门槛；先不实现。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-008',2,'验收','验收','产出探针记录（宿主事件/输出消费能力/失败边界）与设计结论；若宿主不支持对应通道，明确关闭或降级方案；未过门槛前不写实现、不新增 schema/解析器/--run-checks、不配置化 100 行；覆盖 D-007 Phase 2 指标与退出条件。');
INSERT INTO section(doc_id,seq,kind,heading,body) VALUES('T-008',3,'进展','进展','2026-12-20 fall 第二轮反馈事实：① PreToolUse 按路径注入提醒未见，只见拦截；② 上下文压缩后每轮仍见 brief/触发摘要（UserPromptSubmit 持续注入），是否重注与宿主保留无法区分；③ 子代理工具确实受 hook 拦截（4 次 BrowserEvaluate 拒绝记录在子代理会话指纹），触发摘要是否继承未验证（主代理手动传入口与审查项）；④ Stop 类交付前阻塞未验证（verify 显示仅接 UserPromptSubmit、PreToolUse）。以上供 Phase 2 探针设计，不据此实现。');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-001',1,'2026-12-16T11:12:35','create','{"title": "AGENTS.md 模板按操作手册重构", "kind": "decision"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-001',2,'2026-12-16T11:12:53','update','{"section": "背景", "body": "旧模板把「硬约束表」「工作流」和重复的「失败不得声称完成」放进索引层，出现自相矛盾、跳到无标题编号才能找到文档、缺少边界分层等问题；fall 接入后集中暴露。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-001',3,'2026-12-16T11:12:54','update','{"section": "决策", "body": "模板重构为命令前置、模块、场景入口、代码风格、边界三层、提交、验证与未覆盖情形；不复述 hook 已强制的规则，面向填表人的提示移回文档，行数目标 ≤90；场景入口写真实路径或带标题条目。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-001',4,'2026-12-16T11:13:09','status','{"anchor": "AGENTS.md.template;skill/assets/example-AGENTS.md"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-002',1,'2026-12-16T11:12:35','create','{"title": "以 fall 作为迭代验证场", "kind": "decision"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-002',2,'2026-12-16T11:12:56','update','{"section": "背景", "body": "R10 多行正文误报、场景入口引用不存在的知识库等问题在源仓库自测中未暴露，由 fall 实战接入才发现。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-002',3,'2026-12-16T11:12:57','update','{"section": "决策", "body": "模板、校验或文档资产改动先在 fall 的实际 AGENTS.md、agent/docs 与知识库试跑，再执行 package.py；通用规则写入使用说明书 §7.4，具体验证场记入 evaluation/roadmap.md。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-002',4,'2026-12-16T11:13:10','status','{"anchor": "docs/使用说明书.md;evaluation/roadmap.md"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-003',1,'2026-12-16T11:12:36','create','{"title": "R10 多行正文误报修复回移源仓库", "kind": "decision"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-003',2,'2026-12-16T11:12:56','update','{"section": "背景", "body": "源仓库 ai_doc.py 的 R10 用 splitlines() 与 dump_body(conn) 列表直接比较，正文含换行时必然误报；fall 本地修复未回流会随升级丢失。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-003',3,'2026-12-16T11:12:58','update','{"section": "决策", "body": "改为先把 dump_body(conn) 按换行拼接再 splitlines() 统一规范化后比较；selftest_docs 增加第 7 个用例覆盖多行正文，用例数与文档同步为 7/7。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-003',4,'2026-12-16T11:13:11','status','{"anchor": "agent/docs/ai_doc.py;agent/docs/selftest_docs.py"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-004',1,'2026-12-16T11:12:37','create','{"title": "安装器默认不改已有 AGENTS.md", "kind": "decision"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-004',2,'2026-12-16T11:12:59','update','{"section": "背景", "body": "新模板新增模块、场景入口、代码风格、边界、提交等需按项目填写的章节；对已有 AGENTS.md 自动追加会带入占位符并可能超过 100 行。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-004',3,'2026-12-16T11:13:00','update','{"section": "决策", "body": "install.py 在 AGENTS.md 已存在时默认不改原文，只列出缺失章节；显式 --append-agents 才追加并先备份为 .bak-时间戳；同步 SKILL.md 与使用说明书。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-004',4,'2026-12-16T11:13:12','status','{"anchor": "skill/scripts/install.py"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-005',1,'2026-12-16T11:12:38','create','{"title": "verify.py 校验与新模板对齐", "kind": "decision"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-005',2,'2026-12-16T11:12:58','update','{"section": "背景", "body": "旧 verify.py 只检查知识库章节与 4 个固定机制词，旧形态文件也能通过，且未跑文档层自检。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-005',3,'2026-12-16T11:12:59','update','{"section": "决策", "body": "增加核心章节（项目/命令/边界/未覆盖情形）硬检查与推荐章节提示，增加 selftest_docs 执行检查；机制词扩充并加独立斜杠-do 的边界正则（避免误伤 agent/docs）；验收项由 15 变 17（跳过 hooks 16）。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-005',4,'2026-12-16T11:13:13','status','{"anchor": "skill/scripts/verify.py;tools/ci.py"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-006',1,'2026-12-18T01:07:43','create','{"title": "公开仓库以源仓库为准，产物经 Release 分发", "kind": "decision"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-006',2,'2026-12-18T01:07:44','update','{"section": "背景", "body": "原先把打包产物目录 agent-kit-skill 单独 git 化并公开为 agent-kit-governance，源仓库 agent-kit 反而没有版本控制。产物是 tools/package.py 单向生成的快照，公开仓库因此缺少源码、构建/测试/evaluation 与真实迭代历史，且容易引导他人直接改产物。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-006',3,'2026-12-18T01:07:45','update','{"section": "决策", "body": "源仓库 agent-kit 作为唯一公开仓库（github.com/Feseis/agent-kit-governance），采用 MIT 许可；发布产物仍由 tools/package.py 单向生成，通过源仓库 tag 对应的 GitHub Release 附件分发；不再把产物目录作为开发仓库或反向同步。公开前清理文档与示例中的本机路径，并由 tools/ci.py 同时扫描源码与产物防回归。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-007',1,'2026-12-18T13:45:00','create','{"title": "知识库触发机制 Phase 1：结构化清单、注入与四行回执", "kind": "decision"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-007',2,'2026-12-18T13:45:01','update','{"section": "背景", "body": "fall 反馈跨模块公共 API/协议/资源生命周期改动后未读 effective-java 索引、计划/子 agent/验证/回执均未体现。根因是知识库触发只有不可判定的散文约定与默认跳过偏置，无结构化真源与检查点。设计评审见 evaluation/design/trigger-refactor.md；用户已拍板：项目级 triggers.json 真源、Phase 1 只做清单+校验+每次消息注入+四行回执、不上 gate 拦截、清单在 build 授权轮内可自迭代、上游不预置通用审查库内容。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-007',3,'2026-12-18T13:45:02','update','{"section": "决策", "body": "1. 以 agent/knowledge/triggers.json 作为机器可读触发真源：version=1，libraries[] 声明 id、scope/exclude（POSIX glob）、entry、actions；缺清单时旧项目行为不变；AGENTS.md 场景入口作为人读路由并指向清单。2. check_knowledge.py 校验 JSON/version、库与入口存在、glob 合法性、正式库声明与 AGENTS 一致性（失败/告警，--strict 告警转失败）；verify.py 增加第 20 项建议检查；tools/ci.py 补跑知识库检查。3. mode.py 在每次 UserPromptSubmit 从清单生成 ≤300 字触发摘要注入上下文，缺失或解析失败静默跳过；不做拦截，由模型自行判断读库；selftest 66→68。4. 收尾回执由三行扩为四行，新增“审查/场景：无 / <库>#<候选与结论>（已读 3–8 条；plan 只读标待写入）”；模板/示例/references/使用说明书同步，example 保持 ≤100 行。5. 多语言按 scope 路径/文件类型路由；多个库命中都读；无对应库在回执写明依据，不静默跳过；上游不预置语言库或通用基线条目。6. triggers.json 可写（build 授权轮内自迭代），校验与 git diff 约束变更；若未来进入 Phase 3 硬拦截需另行设计清单保护。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-008',1,'2026-12-18T14:04:16','create','{"title": "安装必须走打包产物，源仓库 install.py 显式失败", "kind": "decision"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-008',2,'2026-12-18T14:04:17','update','{"section": "背景", "body": "fall 按旧升级说明从源仓库执行 skill/scripts/install.py --only hook --force，因源仓库 skill/assets/agent 由 tools/package.py 打包时才生成，复制 0 个文件却静默成功，规则层停留在旧版 66 组；产物目录 ../agent-kit-skill 在 Phase 1 后未重新打包，仍是旧快照。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-008',3,'2026-12-18T14:04:18','update','{"section": "决策", "body": "1. skill/scripts/install.py 启动时校验 assets/agent 存在，缺失直接退出码 2 并提示先打包；复制 0 个文件同样退出码 2，不再静默成功。2. Phase 1 完成后重新打包 ../agent-kit-skill（含 68 组 selftest、_trigger_summary 的 mode.py、20 项 verify.py、新 SNAPSHOT）。3. 升级说明与排障文档明确：安装/升级必须在产物目录执行 scripts/install.py，源仓库 skill/scripts/install.py 不可直接安装。4. 规则层同步给 fall 需在人工终端用产物目录 install.py --only hook --force --host none。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-009',1,'2026-12-18T15:58:15','create','{"title": "git 默认策略：自动本地 commit，push 与整仓还原归用户", "kind": "decision"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-009',2,'2026-12-18T15:58:16','update','{"section": "背景", "body": "原默认“不主动 commit/push，用户明确要求才提交”在 vibe coding 流程下留下脏工作区风险和恢复成本；社区实践与安全事件表明：本地自动 commit 作检查点已是主流，push 与远端变更应保留人工闸门（CSA 2026-12 gitcopies.com 注入样本诱导 remote add + push --all 外泄历史；Apiiro 2026-11 统计公开仓库 2,539 个真实密钥多经 agent 提交；Anthropic auto mode 也拦截直推 main 与 force-push）。另复核发现 build 下 git reset --hard 等整仓还原命令可绕过受保护路径。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-009',3,'2026-12-18T15:58:17','update','{"section": "决策", "body": "1. 默认自动本地 commit：任务/决策完成即 commit 作小步检查点；提交前跑最小确定性验证（不强制新增测试，无可跑验证写明未验证），失败不提交不声称完成；提交前检查 git status 不含密钥、docs.db、agent/state 等；提交后回报 commit 号与验证结果。2. push 永远由用户决定并在人工终端执行；agent 不 push、不改 remote、不发布。3. 不重写历史：整仓还原/合并/补丁类 git 命令由用户执行；分支创建 -b/-c 豁免。4. 规则层新增 R-GIT-PUSH、R-GIT-REMOTE、R-GIT-REWRITE 全模式拦截，powershell/cmd 包装做字符串兜底；selftest 68→70；文档同步模板/示例(100 行)/AGENTS.md/references 02、04、新增 06/SKILL/README/使用说明书 §4.7/CHANGELOG。5. 既有项目升级须从产物目录 install.py --only hook 同步并更新“提交”段；推送安全仍需托管侧分支保护与出网限制。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-009',4,'2026-12-18T16:01:57','update','{"section": "决策", "body": "1. 默认自动本地 commit：任务/决策完成即 commit 作小步检查点；提交前跑最小确定性验证（不强制新增测试，无可跑验证写明未验证），失败不提交不声称完成；提交前检查 git status 不含密钥、docs.db、agent/state 等；提交后回报 commit 号与验证结果。2. push 永远由用户决定并在人工终端执行；agent 不 push、不改 remote、不发布。3. 不重写历史：整仓还原/合并/补丁类 git 命令由用户执行；分支创建 -b/-c 豁免。4. 规则层新增 R-GIT-PUSH、R-GIT-REMOTE、R-GIT-REWRITE 全模式拦截，powershell/cmd 包装做字符串兜底；selftest 68→70；文档同步模板/示例(100 行)/AGENTS.md/references 02、04、新增 06/SKILL/README/使用说明书 §4.7/CHANGELOG。5. 既有项目升级须从产物目录 install.py --only hook 同步并更新“提交”段；推送安全仍需托管侧分支保护与出网限制。\n6. 自动收尾：验证、重打包、本地 commit、回报结果在同一授权轮内自动完成，不再要求用户追加 do（授权只对当轮消息有效）。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-010',1,'2026-12-18T16:11:52','create','{"title": "防协议漂移：文档一致性守卫与同步清单", "kind": "decision"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-010',2,'2026-12-18T16:11:53','update','{"section": "背景", "body": "Phase 1 改回执协议时只手工同步了记忆中的文件，漏掉 skill/SKILL.md 第 49 行仍写“三行回执”；此前用例计数 66/68/70 也多次靠人工同步。根因：同一协议文本复制在模板/示例/使用说明/SKILL/references/README 等多处，无机器一致性检查；测试全绿只证明代码可用，不证明文档一致。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-010',3,'2026-12-18T16:11:54','update','{"section": "决策", "body": "1. 新增 tools/check_consistency.py 并接入 tools/ci.py：动态统计 selftest/selftest_docs 的 @case 数与文档当前计数比对；断言四行回执/审查场景、自动本地提交与 push 归用户、triggers.json 等关键词出现在约定文件组；扫描当前有效文档（排除 CHANGELOG/历史 export/evaluation）的过期短语；校验模板与示例的提交行、回执行一致。2. skill/references/03 新增“协议同步清单”，列出回执/提交/计数/触发变更分别需同步的文件；根 AGENTS.md 验证段补守卫命令。3. 一次性修复 SKILL.md 旧口径并统一“自动本地提交（commit）”措辞。4. 规则：改协议后必须跑 check_consistency 与 tools/ci.py，不通过不得提交/打包。5. 已做负向验证：注入“回执固定三行”与计数 69/69 均被守卫点名失败。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-011',1,'2026-12-18T17:18:57','create','{"title": "fall 反馈处理：验收偏好、首次提交整理、verify 版本落差与 proc_guard 清理", "kind": "decision"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-011',2,'2026-12-18T17:18:58','update','{"section": "背景", "body": "fall 2026-12-18 真实 使用反馈：1) 用户要求验收默认视为已通过、不每次追问；2) 首次升级自动提交前可能有历史积压；3) 规则层旧 68 组时新 verify.py 仍报 20/20 易误判已同步；4) proc_guard 无 pid 过期记录残留只能人工清；5) 模板/CHANGELOG/一致性守卫同步正向。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-011',3,'2026-12-18T17:18:59','update','{"section": "决策", "body": "1. 采纳验收偏好：交付后默认视为验收通过不追问；保留开工前复述确认、阻塞/高风险先问、验收命令/矩阵必须执行；写入 refs/01、模板、示例(100 行)、AGENTS.md、使用说明书 §4.1，并纳入一致性守卫 ACCEPT_FILES。2. 首次启用自动提交：先看 git status，有积压先整理提交，再按任务分提交（refs/06、使用说明书 §4.7、CHANGELOG）。3. verify.py 的 selftest 检查解析 N/N 并与产物基线 assets/agent/hook/selftest.py 的 @case 数比较，低于基线 FAIL 并提示用产物 install.py --only hook --force 升级；verify 仍 20 项。4. proc_guard.record() 登记新长时进程时自动清理 stale/超 TTL 无 pid 记录，待确认与坏 ts 不自动清；doctor 提示补全可复制命令；selftest 在 case 62 增断言（仍 70）。5. 规则层改动以补丁交人工终端应用；其余文档/工具改动本地提交（不 push）。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-012',1,'2026-12-19T15:33:25','create','{"title": "fall 反馈裁决：触发摘要无损降级、提示非强制、可执行检查仅文档约定", "kind": "decision"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-012',2,'2026-12-19T15:33:26','update','{"section": "背景", "body": "fall 2026-12-19 反馈：triggers 摘要在 5 库时 300 字整串截断、后 2 库静默消失、note 未注入；建议 PreToolUse 按路径提醒/压缩重注/子 agent 继承；要求区分提示与强制、知识库模板加可执行检查、交付前阻塞；AGENTS 100 行紧。另共享 fall 素材复盘显示 validate_frames 每次跑但覆盖不全（漏横向/方向/距离/跨文件同步），预览失真与 MD5 锁死错误基线。经架构/成本/反方集群评审一致：摘要截断是真实缺陷，其余分别属文档推广与宿主未知设计项。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-012',3,'2026-12-19T15:33:28','update','{"section": "决策", "body": "1. 立即修 mode.py _trigger_summary：按 id 排序、目标 ≤300 字、完整→紧凑→全部库 id+清单路径三档无损降级，任何库 id 不丢；note 仅人读不注入，actions 标需自查；selftest 67/68 更新仍 70。2. 措辞统一为“机器可读触发清单（仅提示，不强制拦截）”，并纳入一致性守卫必需/过期短语。3. 知识库模板与 README 增加「可执行检查」约定（来自真实返工证据、必须见过失败、优先挂保存/交付链路、列明不覆盖、失败不得声称完成；无则写无仅提示）；不做 checks schema 与 --run-checks（复杂执行面/安全/跨平台，当前一例不成立）。4. 100 行上限不配置化，库路由交给 triggers.json、场景入口只写任务域，满了合并替换。5. PreToolUse 路径提醒、压缩重注、子 agent 自动继承、交付前阻塞、回执机器校验、解析器均不做，统一进 T-008 先做宿主探针与 Phase 2 观测，过门槛另立决策。6. 本轮后冻结，不再在缺陷/推广/未知设计间摇摆。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-013',1,'2026-12-20T01:27:40','create','{"title": "fall 2026-12-20 反馈裁决：BrowserEvaluate 误判、控制流归因、升级同步与验证分层", "kind": "decision"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-013',2,'2026-12-20T01:27:54','update','{"section": "背景", "body": "fall 2026-12-20 第二轮反馈：规则层已含 2026-12-19 补丁，selftest 70/70、verify 20/20、doctor 通过；但 agent/CHANGELOG.md 仍停在 12-18，仓库无 scripts/verify.py；12-19~12-20 共 1235 条审计、deny 9 条，其中 4 条 BrowserEvaluate 只读 DOM 求值被判 R-UNRESOLVED-TARGET、1 条只读 for+cmp 被判 R-PLAN-PROTECTED、plan 下知识库声明的自定义检查脚本 asset_gate.py 被 R-PLAN-SHELL 拒；L2 触发摘要缺「actions 需自查」；建议 references 明确验证力度按风险分层。5 库可执行检查与 check_knowledge --strict 均通过；map-editor/asset-editor 适用范围未随 triggers.json 同步属项目侧疏漏。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('D-013',3,'2026-12-20T01:27:55','update','{"section": "决策", "body": "1. BrowserEvaluate/非 shell script：_common.extract_command 仅对 shell 类工具读取 script，非 shell 工具的 JS/evaluate 脚本不再按 shell 命令解析；browserevaluate 加入 READ_TOOLS（宿主约定只读页面检查，plan/build 放行）；不按 JS 内容做静态白名单；selftest 扩展 case 14。\n\n2. 控制流归因：plan 下在受保护路径扫描前先判 for/while/if 控制流，返回 R-PLAN-SHELL 与拆条提示；不放宽控制流（解析复杂、可藏写/删），build 下保持受保护路径 token 兜底；单条 diff/cmp 只读仍放行，非回归；selftest 扩展 case 59，references/04 写明。\n\n3. 自定义检查脚本：plan 下任意脚本被 R-PLAN-SHELL 拒属设计拒绝，不移入白名单、不加 checks schema/--run-checks；知识库可执行检查约定补充「在 build/交付链路执行」。\n\n4. 升级链路：install.py 的 --only 模式随 --force 复制顶层 assets/agent/CHANGELOG.md；文档统一 scripts/*.py 在产物目录执行、--target 指向目标仓库、目标仓库无 scripts/；模板/示例知识库校验命令改为产物目录路径；CHANGELOG 升级步骤同步说明。\n\n5. 触发摘要：mode.py 的 L1/L2 降级摘要补「actions 需自查，不自动判定」，≤300 字与全库不丢保持；selftest case 67 断言 L1/L2；L2 仅库 id 的最小信息量按 D-012 接受。\n\n6. 验证力度按风险分层：写入 references/01、模板/示例验证段、使用说明书与根 AGENTS；低风险样式/文案一次目视或计算样式确认即可，不堆叠隔离实例+浏览器代理+全量校验；高风险不降级；纳入 check_consistency 关键词组。\n\n7. T-008：记录 fall 宿主观察（PreToolUse 路径提醒未见；压缩后每轮注入无法区分重注或宿主保留；子代理工具确实受 hook 拦截但触发摘要继承未验证；Stop 阻塞未验证，仅接 UserPromptSubmit/PreToolUse），不实现 Phase 2。\n\n8. 项目侧疏漏（适用范围漂移、CHANGELOG/未提交升级）不纳入通用规则；知识库维护约定补 triggers.json scope 变化反向同步 00-使用说明。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('M-001',1,'2026-12-17T21:56:50','create','{"title": "第三方使用反馈闭环", "kind": "manual"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('M-001',2,'2026-12-17T21:57:03','update','{"section": "步骤", "body": "适用：agent-kit 在真实项目（当前 fall）使用若干轮后，由第三方 agent 基于该项目的真实使用记录向上游反馈数据，上游核对后决定是否迭代；与 D-002（以 fall 作为迭代验证场）配合使用。\n\n1. 触发时机\n- 模板、校验、文档资产或规则层发生变更并安装到真实项目后；\n- 真实工作跑了若干轮，或自上次反馈经过一段时间、一批改动完成；\n- 用户要求复盘使用效果，或上游准备下一轮迭代之前。\n- 不按感受汇报：必须有真实使用记录（audit.jsonl 时间线、agent/docs 的 updated/rev、命令输出）。\n\n2. 发起与范围\n- 由用户把上游提示词转发给项目侧 agent，或新开会话做无历史依赖的回溯演练；\n- 明确时间窗（如某时刻之后）或轮次（最近 N 轮）；跨会话看不到完整对话时，用 audit 时间线、docs 的 updated/rev 与用户补充信息还原，不编造，缺数据明说。\n\n3. 调查维度（按节回传）\nA 使用概况：实际做过什么类型工作、用过/未用过哪些新版能力及原因。\nB 回溯与跨会话记忆：是否用了 brief 与 export/00-索引.md、命令次数、输出是否够、与 DB 是否一致、缺什么；是否有约定或上下文丢失实例及如何找回。\nC 文档工具手感：edit --create/--after/--before/空白拒绝是否顺手、check 与 --verify 分离的影响、dump/export/索引同步与漂移。\nD 规则层：audit allow/deny 按规则计数、逐条 deny 合理性、有无误拒/漏拒/绕行、提示是否可懂、doctor 只读与进程分列。\nE 知识库：条目增改与索引同步、check_knowledge --strict 输出、纯章节库 note、验证依据/日期维护成本、过时内容。\nF 成本与副作用：新增步骤与理解成本、旧误拒是否消失、新问题、是否降低效率或需要人工介入。\nG 建议与总评：最想改的 1–3 件、不建议改的、下一轮期待、正收益/持平/负担。\n\n4. 回传约束\n- 只读调查：不改项目文件、不写状态、不跑写盘命令；被闸门拒绝就记录该拒绝本身，不绕过；\n- 只报真实观察，不推测不编造；未使用/未遇到明确写「未使用/未遇到」；\n- 每条结论附证据：文件路径+行号、audit 时间/规则号/命令摘要、命令输出摘要；\n- 中文，按 A–G 分节，控制在约 1200 字内，问题项直接给命令或反例。\n\n5. 上游接续动作\n- 核对：把回传证据与代码、audit、文档逐条比对，区分真实缺陷、历史噪音与误报；\n- 裁决：按目标契合与安全边界决定改/缓/不改，不接受逐条补白名单式补救，同类根因一次改透；\n- 形成迭代清单并实现；必要时与项目侧再做一轮交叉评审（只读）；\n- 复测：selftest / selftest_docs / ai_doc check / check_knowledge / tools/ci.py，重新打包并给出同步要点；\n- 更新 CHANGELOG 与相关文档；把新结论写回 agent/docs 或知识库。\n\n6. 禁止事项\n- 不把使用体验当唯一证据，不以模型自觉替代审计数据；\n- 不绕过闸门取数据，不修改上游源仓库；\n- 不把一次性项目细节写进通用模板，跨项目可复用的才回写模板/references。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('M-001',3,'2026-12-17T21:57:10','update','{"section": "触发关键词", "body": "- 主关键词：使用反馈、第三方反馈、反馈复盘\n- 辅助：模型自迭代、M-001\n- 检索：ai_doc.py --read-only search 使用反馈；ai_doc.py --read-only get M-001 --format md\n- 场景：真实使用后收集反馈、复盘与迭代"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('M-001',4,'2026-12-17T22:14:14','update','{"section": "复盘原则", "body": "1. 多轮问询：复盘不是一次性报告。由用户在上游与项目侧之间转发，上游按回传证据继续追问未答点、证据缺口与新疑点，直到边界确认；未答不视为完成。\n\n2. 根因优先与重构判定：不接受逐条补白名单、加特例的补救式修改。收到反馈先分析根因与影响面，再判断重构必要性；值得重构就整体重构、同类根因一次改透，并在方案中写明根因与改动范围，确认后再动手。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('S-001',1,'2026-12-16T11:12:38','create','{"title": "仓库布局与单向打包边界", "kind": "spec"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('S-001',2,'2026-12-16T11:13:00','update','{"section": "条目", "body": "仓库分三层与分发边界：agent/hook 规则层、agent/docs 资产层、agent/knowledge 通用知识库骨架；skill/ 是分发模板与脚本，docs/ 使用说明书为源；tools/package.py 单向生成 ../agent-kit-skill 并写 SNAPSHOT，不做反向同步；发布产物不得手改。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('S-001',3,'2026-12-16T11:13:14','status','{"anchor": "tools/package.py"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-001',1,'2026-12-18T10:18:56','create','{"title": "环境可达性检查（verify.py）", "kind": "todo"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-001',2,'2026-12-18T10:19:13','update','{"section": "目标", "body": "在 skill/scripts/verify.py 增加两项确定性检查：① 解析 AGENTS.md 标准 Markdown 相对链接（跳过外链与锚点，不解析 Obsidian 双链），以 realpath 校验目标存在并输出当前是否为 worktree；② 从 .trae/hooks.json 命令中抽取 agent/...py、scripts/...py 路径并核对存在。外链或无法本地解析的跨仓库路径跳过并提示，不算失败。校验项由 19 增至 21，同步 docs/使用说明书.md、skill/references/04-排障与验收.md 与 CHANGELOG。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-001',3,'2026-12-18T10:19:14','update','{"section": "验收", "body": "构造主仓链接有效、worktree 链接失效两个 fixture，后者 FAIL 并点名文件与链接目标；外链不误报；py -3 tools/ci.py 全过（verify 21/21，跳过 hooks 20/20）。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-002',1,'2026-12-18T10:18:57','create','{"title": "资产层只读增强（related / brief --task / R14）", "kind": "todo"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-002',2,'2026-12-18T10:19:15','update','{"section": "目标", "body": "在 agent/docs/ai_doc.py 增加只读能力：① related <路径> 按 anchor 精确/前缀匹配并叠加一跳 link/supersedes，按生效/已废弃/待办分组输出并支持 --json；② brief --task <描述> 对 title/body/anchor 做关键词检索，输出相关生效条目、已废弃警告、相关待办，每条附 updated、anchor 是否存在、最近 verify 结果，顶部固定声明文档记忆不等于代码或线上事实；③ check 新增 R14：生效条目正文或 cites 链接指向已废弃/已删除条目时报出，supersedes 字段与 rel=supersedes 豁免。在 agent/hook/script_effects.py 登记 related 为 read（plan 下可调用），不改 schema。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-002',3,'2026-12-18T10:19:16','update','{"section": "验收", "body": "related agent/docs/ai_doc.py 命中 D-003/D-005；brief --task 结果合理且带声明；R14 fixture 命中且不误伤合法替代链；selftest.py、selftest_docs.py（13→N）、ai_doc check、check_knowledge.py、tools/ci.py 全过；references/03 同步。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-003',1,'2026-12-18T10:18:58','create','{"title": "doctor 消息事件接线确认", "kind": "todo"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-003',2,'2026-12-18T10:19:17','update','{"section": "目标", "body": "让 doctor.py 能给出 UserPromptSubmit 已接通的运行时证据：推荐方案为 mode.py 每次判定追加轻量 audit（rule=R-MODE-SET，含 mode 与会话指纹，不记录用户原话），doctor.py 增加消息事件运行时证据判定；若只有 PreToolUse 记录则提示静态已配、运行时未确认。同步 selftest.py（66→67）、agent/hook/README.md、skill/references/04 与 CHANGELOG。保守备选为 doctor 仅读 hooks.json 报静态状态；采用推荐方案需实现前确认。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-003',3,'2026-12-18T10:19:18','update','{"section": "验收", "body": "发送一条普通消息后 doctor 显示消息事件已接通；audit 无原话泄漏；selftest.py 67/67；tools/ci.py 全过。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-004',1,'2026-12-18T10:18:59','create','{"title": "效果证据与真实试点", "kind": "todo"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-004',2,'2026-12-18T10:19:25','update','{"section": "目标", "body": "补强结果有效性证据：设计负向基准任务集（越权写、误删、遗忘既有决策、跨会话接续、worktree 规则失效），增加重复次数并采集误拒率、授权沟通条数、绕过或关闭 hook 次数、新会话首轮追问数、越界改动等指标；按 M-001 跟进反馈者作为设计顾问/真实试点，不把未安装反馈当使用证据。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-004',3,'2026-12-18T10:19:26','update','{"section": "验收", "body": "形成可复跑评测资产与报告（位于 evaluation/），至少能在接入前后拉开可量化差异；真实试点有真实使用记录回传并按 M-001 留痕。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-005',1,'2026-12-18T10:19:00','create','{"title": "公开化补强", "kind": "todo"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-005',2,'2026-12-18T10:19:27','update','{"section": "目标", "body": "面向公开仓库补齐可信度与首次安装体验：新增 GitHub Actions 在 push/PR 运行 tools/ci.py（先确认跨平台兼容）；补 issue/PR 模板与简短 CONTRIBUTING；用 v0.1.0 Release 附件 zip 做一次干净目录安装验证；核对 README 公开仓库与 Release 说明一致。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-005',3,'2026-12-18T10:19:28','update','{"section": "验收", "body": "Actions 首轮全过（平台限制则文档写明并降级为本地 CI 说明）；Release 附件按 README 可完成安装并跑通 verify；贡献入口文档落盘。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-006',1,'2026-12-18T10:19:01','create','{"title": "高风险模块设计评审（Task Build / 外部只读索引）", "kind": "todo"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-006',2,'2026-12-18T10:19:29','update','{"section": "目标", "body": "在不写实现代码的前提下评审两个候选可选模块边界并出设计文档：① 显式 Task Build 最小授权（显式开启关闭、范围、撤销、结束不可恢复、跨会话恢复仅由用户原话触发，拒绝 Persistent Policy 与自动恢复）；② 外部 Markdown/Obsidian 只读索引（来源清单、指纹缓存、不替换 docs.db 真源）。包含威胁模型、拒绝清单与验收矩阵。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-006',3,'2026-12-18T10:19:30','update','{"section": "验收", "body": "两份设计评审文档落盘（evaluation/ 或 agent/docs）；明确开关、存储位置、与现有不变量及 fail-closed 的相容性和不做什么；未获确认前不进入实现。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-007',1,'2026-12-18T10:41:20','create','{"title": "知识库触发机制重构（设计评审待拍板）", "kind": "todo"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-007',2,'2026-12-18T10:41:21','update','{"section": "目标", "body": "按 evaluation/design/trigger-refactor.md 的推荐方案分阶段重构知识库触发机制：Phase 1 落地结构化触发清单 agent/knowledge/triggers.json、check_knowledge/verify 校验、mode.py UserPromptSubmit 注入触发摘要、模板与四行回执协议；v1 不上 gate 硬拦截，Phase 2 再采观测证据。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-007',3,'2026-12-18T10:41:22','update','{"section": "验收", "body": "设计评审经用户拍板；Phase 1 改动完成并通过 tools/ci.py（selftest、selftest_docs、ai_doc check、check_knowledge --strict、verify 20 项）；旧项目无清单行为不变；不修改 fall。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-007',4,'2026-12-18T13:45:04','update','{"section": "进展", "body": "设计评审已定稿并拍板 6 项；Phase 1 源仓库改动完成（triggers.json 校验、verify 第 20 项、ci 知识库检查、模板/协议/四行回执/文档计数同步）。agent/hook 三文件补丁（mode.py 摘要注入、selftest 68、README 计数）待人工终端应用；补丁副本中 tools/ci.py 全过（selftest 68/68、docs 13/13、verify 20/20）。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-007',5,'2026-12-18T13:51:45','update','{"section": "进展", "body": "Phase 1 已完成：triggers.json 校验（check_knowledge.py）、verify 第 20 项、tools/ci.py 知识库检查、模板/协议/四行回执/文档计数同步；agent/hook 三文件补丁（mode.py 触发摘要注入、selftest 68、README 计数）已在人工终端应用，selftest 68/68、selftest_docs 13/13、verify 20/20、tools/ci.py 全过。待办：Phase 2 观测与按需 Phase 3 评估。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-007',6,'2026-12-18T14:04:19','update','{"section": "进展", "body": "Phase 1 已完成：triggers.json 校验（check_knowledge.py）、verify 第 20 项、tools/ci.py 知识库检查、模板/协议/四行回执/文档计数同步；agent/hook 三文件补丁（mode.py 触发摘要注入、selftest 68、README 计数）已在人工终端应用，selftest 68/68、selftest_docs 13/13、verify 20/20、tools/ci.py 全过。后续：install.py 安装源防呆并重新打包 ../agent-kit-skill（见 D-008）。待办：Phase 2 观测与按需 Phase 3 评估。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-008',1,'2026-12-19T15:33:29','create','{"title": "Phase 2 宿主探针与设计（PreToolUse 路径提醒/压缩重注/子 agent/交付阻塞）", "kind": "todo"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-008',2,'2026-12-19T15:33:30','update','{"section": "目标", "body": "按 D-007/D-012 做 Phase 2 证据与设计：探针验证 Trae/兼容宿主是否支持 PreToolUse 按工具路径注入提醒、上下文压缩重注、子 Agent 继承命中库；评估交付前可执行命令阻塞（Stop 等事件）与回执机器校验的可行性与门槛；先不实现。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-008',3,'2026-12-19T15:33:31','update','{"section": "验收", "body": "产出探针记录（宿主事件/输出消费能力/失败边界）与设计结论；若宿主不支持对应通道，明确关闭或降级方案；未过门槛前不写实现、不新增 schema/解析器/--run-checks、不配置化 100 行；覆盖 D-007 Phase 2 指标与退出条件。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('T-008',4,'2026-12-20T01:28:00','update','{"section": "进展", "body": "2026-12-20 fall 第二轮反馈事实：① PreToolUse 按路径注入提醒未见，只见拦截；② 上下文压缩后每轮仍见 brief/触发摘要（UserPromptSubmit 持续注入），是否重注与宿主保留无法区分；③ 子代理工具确实受 hook 拦截（4 次 BrowserEvaluate 拒绝记录在子代理会话指纹），触发摘要是否继承未验证（主代理手动传入口与审查项）；④ Stop 类交付前阻塞未验证（verify 显示仅接 UserPromptSubmit、PreToolUse）。以上供 Phase 2 探针设计，不据此实现。"}');
COMMIT;
