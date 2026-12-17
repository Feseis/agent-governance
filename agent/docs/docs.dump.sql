-- agent docs dump (2026-12-18T01:07:45)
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
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('M-001','manual','第三方使用反馈闭环','生效',1,'2026-12-17','2026-12-17',NULL,NULL,'AGENTS.md;docs/使用说明书.md',NULL);
INSERT INTO doc(id,kind,title,status,seq,created,updated,supersedes,deleted_at,anchor,verify) VALUES('S-001','spec','仓库布局与单向打包边界','生效',1,'2026-12-16','2026-12-16',NULL,NULL,'tools/package.py',NULL);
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
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('M-001',1,'2026-12-17T21:56:50','create','{"title": "第三方使用反馈闭环", "kind": "manual"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('M-001',2,'2026-12-17T21:57:03','update','{"section": "步骤", "body": "适用：agent-kit 在真实项目（当前 fall）使用若干轮后，由第三方 agent 基于该项目的真实使用记录向上游反馈数据，上游核对后决定是否迭代；与 D-002（以 fall 作为迭代验证场）配合使用。\n\n1. 触发时机\n- 模板、校验、文档资产或规则层发生变更并安装到真实项目后；\n- 真实工作跑了若干轮，或自上次反馈经过一段时间、一批改动完成；\n- 用户要求复盘使用效果，或上游准备下一轮迭代之前。\n- 不按感受汇报：必须有真实使用记录（audit.jsonl 时间线、agent/docs 的 updated/rev、命令输出）。\n\n2. 发起与范围\n- 由用户把上游提示词转发给项目侧 agent，或新开会话做无历史依赖的回溯演练；\n- 明确时间窗（如某时刻之后）或轮次（最近 N 轮）；跨会话看不到完整对话时，用 audit 时间线、docs 的 updated/rev 与用户补充信息还原，不编造，缺数据明说。\n\n3. 调查维度（按节回传）\nA 使用概况：实际做过什么类型工作、用过/未用过哪些新版能力及原因。\nB 回溯与跨会话记忆：是否用了 brief 与 export/00-索引.md、命令次数、输出是否够、与 DB 是否一致、缺什么；是否有约定或上下文丢失实例及如何找回。\nC 文档工具手感：edit --create/--after/--before/空白拒绝是否顺手、check 与 --verify 分离的影响、dump/export/索引同步与漂移。\nD 规则层：audit allow/deny 按规则计数、逐条 deny 合理性、有无误拒/漏拒/绕行、提示是否可懂、doctor 只读与进程分列。\nE 知识库：条目增改与索引同步、check_knowledge --strict 输出、纯章节库 note、验证依据/日期维护成本、过时内容。\nF 成本与副作用：新增步骤与理解成本、旧误拒是否消失、新问题、是否降低效率或需要人工介入。\nG 建议与总评：最想改的 1–3 件、不建议改的、下一轮期待、正收益/持平/负担。\n\n4. 回传约束\n- 只读调查：不改项目文件、不写状态、不跑写盘命令；被闸门拒绝就记录该拒绝本身，不绕过；\n- 只报真实观察，不推测不编造；未使用/未遇到明确写「未使用/未遇到」；\n- 每条结论附证据：文件路径+行号、audit 时间/规则号/命令摘要、命令输出摘要；\n- 中文，按 A–G 分节，控制在约 1200 字内，问题项直接给命令或反例。\n\n5. 上游接续动作\n- 核对：把回传证据与代码、audit、文档逐条比对，区分真实缺陷、历史噪音与误报；\n- 裁决：按目标契合与安全边界决定改/缓/不改，不接受逐条补白名单式补救，同类根因一次改透；\n- 形成迭代清单并实现；必要时与项目侧再做一轮交叉评审（只读）；\n- 复测：selftest / selftest_docs / ai_doc check / check_knowledge / tools/ci.py，重新打包并给出同步要点；\n- 更新 CHANGELOG 与相关文档；把新结论写回 agent/docs 或知识库。\n\n6. 禁止事项\n- 不把使用体验当唯一证据，不以模型自觉替代审计数据；\n- 不绕过闸门取数据，不修改上游源仓库；\n- 不把一次性项目细节写进通用模板，跨项目可复用的才回写模板/references。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('M-001',3,'2026-12-17T21:57:10','update','{"section": "触发关键词", "body": "- 主关键词：使用反馈、第三方反馈、反馈复盘\n- 辅助：模型自迭代、M-001\n- 检索：ai_doc.py --read-only search 使用反馈；ai_doc.py --read-only get M-001 --format md\n- 场景：真实使用后收集反馈、复盘与迭代"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('M-001',4,'2026-12-17T22:14:14','update','{"section": "复盘原则", "body": "1. 多轮问询：复盘不是一次性报告。由用户在上游与项目侧之间转发，上游按回传证据继续追问未答点、证据缺口与新疑点，直到边界确认；未答不视为完成。\n\n2. 根因优先与重构判定：不接受逐条补白名单、加特例的补救式修改。收到反馈先分析根因与影响面，再判断重构必要性；值得重构就整体重构、同类根因一次改透，并在方案中写明根因与改动范围，确认后再动手。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('S-001',1,'2026-12-16T11:12:38','create','{"title": "仓库布局与单向打包边界", "kind": "spec"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('S-001',2,'2026-12-16T11:13:00','update','{"section": "条目", "body": "仓库分三层与分发边界：agent/hook 规则层、agent/docs 资产层、agent/knowledge 通用知识库骨架；skill/ 是分发模板与脚本，docs/ 使用说明书为源；tools/package.py 单向生成 ../agent-kit-skill 并写 SNAPSHOT，不做反向同步；发布产物不得手改。"}');
INSERT INTO rev(doc_id,rev,ts,op,payload) VALUES('S-001',3,'2026-12-16T11:13:14','status','{"anchor": "tools/package.py"}');
COMMIT;
