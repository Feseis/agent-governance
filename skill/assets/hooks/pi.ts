/**
 * agent-governance 的 pi 宿主接线（薄传输层）。
 *
 * 判定全部在 .agov/hook：这里只把 pi 事件翻成 stdin JSON 交给 gate.py / mode.py，
 * 再把退出码翻成 pi 的 block 结论；不写任何判定规则。
 *   input  -> mode.py set --stdin-json（每条用户消息重判 plan/build 会话槽）
 *   context -> 把 mode.py 的判定说明临时挂到当次请求（不落会话记录）
 *   tool_call -> gate.py（退出码 0 放行、2 阻断；启动失败/超时/异常一律阻断）
 *
 * 由 install.py --host pi 写入 <repo>/.pi/extensions/agent-governance.ts。
 * .pi/extensions 属 pi 的 project trust 资源：未信任的项目不会加载本文件。
 */
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { delimiter, join } from "node:path";

const ADAPTER = "pi";
const HOOK_TIMEOUT_MS = 30000;
const MAX_ROOT_DEPTH = 12;

/** 从 cwd 向上找含 .agov/hook/gate.py 的仓库根；非 agent-governance 仓库返回 null（静默放行）。 */
function findRoot(start: string): string | null {
	let dir = start || process.cwd();
	for (let i = 0; i < MAX_ROOT_DEPTH; i++) {
		if (existsSync(join(dir, ".agov", "hook", "gate.py"))) return dir;
		const parent = join(dir, "..");
		if (parent === dir) break;
		dir = parent;
	}
	return null;
}

/** 可用解释器候选：Windows 过滤 Microsoft Store 的 WindowsApps 别名，并回退 py -3。 */
function pythonCandidates(): string[][] {
	const out: string[][] = [];
	const dirs = (process.env.PATH || "").split(delimiter).filter(Boolean);
	const names = process.platform === "win32" ? ["python.exe", "python3.exe"] : ["python3", "python"];
	for (const name of names) {
		for (const dir of dirs) {
			if (process.platform === "win32" && /windowsapps/i.test(dir)) continue;
			const exe = join(dir, name);
			if (existsSync(exe)) out.push([exe]);
		}
	}
	out.push(process.platform === "win32" ? ["py", "-3"] : ["python3"]);
	out.push(process.platform === "win32" ? ["python"] : ["python"]);
	return out;
}

type HookResult = { code: number; stdout: string; stderr: string };

/** 运行治理脚本：stdin 喂事件 JSON，返回退出码与输出；任何异常都转成非 0（阻断）。 */
function runHook(root: string, script: string, args: string[], payload: unknown): Promise<HookResult> {
	const target = join(root, ".agov", "hook", script);
	const input = JSON.stringify(payload);
	const candidates = pythonCandidates();
	return new Promise((resolve) => {
		let index = 0;
		const attempt = () => {
			if (index >= candidates.length) {
				resolve({ code: -1, stdout: "", stderr: "[agent-hook] R-PI-NOPY: 未找到可用的 Python 3.9+ 解释器" });
				return;
			}
			const [cmd, ...prefix] = candidates[index++];
			let settled = false;
			let stdout = "";
			let stderr = "";
			const child = spawn(cmd, [...prefix, "-X", "utf8", target, ...args], {
				cwd: root,
				env: { ...process.env, AGENT_GOVERNANCE_HOST: "1", AGENT_GOVERNANCE_ADAPTER: ADAPTER },
				stdio: ["pipe", "pipe", "pipe"],
				windowsHide: true,
			});
			const timer = setTimeout(() => {
				if (settled) return;
				settled = true;
				try {
					child.kill();
				} catch {
					/* 已退出 */
				}
				resolve({ code: -1, stdout, stderr: `${stderr}\n[agent-hook] R-PI-TIMEOUT: hook 超时（${HOOK_TIMEOUT_MS}ms）` });
			}, HOOK_TIMEOUT_MS);
			child.stdout.on("data", (chunk) => {
				stdout += chunk.toString("utf8");
			});
			child.stderr.on("data", (chunk) => {
				stderr += chunk.toString("utf8");
			});
			child.on("error", (err: NodeJS.ErrnoException) => {
				clearTimeout(timer);
				if (settled) return;
				settled = true;
				if (err.code === "ENOENT") {
					attempt();
					return;
				}
				resolve({ code: -1, stdout, stderr: String(err.message || err) });
			});
			child.on("close", (code) => {
				clearTimeout(timer);
				if (settled) return;
				settled = true;
				resolve({ code: code == null ? -1 : code, stdout, stderr });
			});
			try {
				child.stdin.end(input);
			} catch {
				/* 子进程已退出 */
			}
		};
		attempt();
	});
}

export default function agentGovernance(pi: any): void {
	const contexts = new Map<string, string>();
	const contextSeen = new Map<string, number>();

	/** 同一轮第二次及以后的请求：剔除「〔首步〕…；」复述限定句，避免每步重复要求复述。 */
	function stripFirstStep(text: string): string {
		return text.replace(/〔首步〕[^；\n]*；/g, "");
	}

	function sessionOf(ctx: any): string {
		try {
			return String(ctx.sessionManager.getSessionId() || "");
		} catch {
			return "";
		}
	}

	pi.on("input", async (event: any, ctx: any) => {
		const root = findRoot(ctx?.cwd || process.cwd());
		if (!root) return undefined;
		if (event?.source === "extension") return undefined; // 扩展注入的消息不重判
		const session = sessionOf(ctx);
		// 子代理血缘（D-065）：子 pi 进程由 subagent 扩展 spawn 时继承本进程环境变量，
		// 因此 env 里的 session 不等于自身 session 时即为父会话；子进程随后把自己写回 env。
		const inherited = String(process.env.AGENT_GOVERNANCE_SESSION_ID || "");
		const parent = inherited && inherited !== session ? inherited : "";
		const res = await runHook(root, "mode.py", ["set", "--stdin-json"], {
			hook_event_name: "UserPromptSubmit",
			session_id: session,
			prompt: event?.text || "",
			parent_session_id: parent,
		});
		if (session) process.env.AGENT_GOVERNANCE_SESSION_ID = session;
		let injected = "";
		if (res.code === 0 && res.stdout.trim()) {
			try {
				const data = JSON.parse(res.stdout);
				const text = data?.hookSpecificOutput?.additionalContext;
				if (typeof text === "string") injected = text.trim();
			} catch {
				injected = "";
			}
		}
		if (injected) {
			contexts.set(session, injected);
			contextSeen.set(session, 0);
		} else {
			contexts.delete(session);
			contextSeen.delete(session);
		}
		return undefined; // 不改写、不拦截用户消息
	});

	pi.on("context", async (event: any, ctx: any) => {
		const sid = sessionOf(ctx);
		const stored = contexts.get(sid);
		if (!stored) return undefined;
		const seen = contextSeen.get(sid) || 0;
		contextSeen.set(sid, seen + 1);
		const text = seen === 0 ? stored : stripFirstStep(stored);
		const messages = Array.isArray(event?.messages) ? event.messages : [];
		return {
			messages: [...messages, { role: "user", content: [{ type: "text", text }], timestamp: Date.now() }],
		};
	});

	pi.on("tool_call", async (event: any, ctx: any) => {
		const root = findRoot(ctx?.cwd || process.cwd());
		if (!root) return undefined;
		const res = await runHook(root, "gate.py", [], {
			hook_event_name: "PreToolUse",
			session_id: sessionOf(ctx),
			tool_name: event?.toolName || "",
			tool_input: event?.input ?? {},
			tool_use_id: event?.toolCallId || "",
		});
		if (res.code === 0) return undefined;
		const reason = (res.stderr || res.stdout || "").trim() || "[agent-hook] gate 未返回可读原因";
		return { block: true, reason };
	});
}
