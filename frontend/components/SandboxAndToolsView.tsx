"use client";

import React, { useState } from "react";
import { BarChart3, Calculator, Code2, Languages, Play, Sparkles, Terminal } from "lucide-react";
import { apiFetch } from "@/lib/api";

const SAMPLE_PYTHON = `import math, statistics

scores = [88, 92, 79, 95, 84, 91]
print("Count:", len(scores))
print("Mean:", round(statistics.mean(scores), 2))
print("StdDev:", round(statistics.stdev(scores), 2))
print("Sqrt(144):", math.sqrt(144))`;

export default function SandboxAndToolsView({ defaultModel, language }: { defaultModel: string; language: string }) {
  const [code, setCode] = useState(SAMPLE_PYTHON);
  const [sbOut, setSbOut] = useState<{ stdout: string; stderr: string; duration_ms: number; success: boolean } | null>(null);
  const [sbErr, setSbErr] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  const [calcExpr, setCalcExpr] = useState("(1250 * 1.18) + sqrt(256)");
  const [calcRes, setCalcRes] = useState<string>("");

  const [csvText, setCsvText] = useState("product,revenue,units\nStarter,4200,140\nPro,12800,160\nEnterprise,29500,59");
  const [dataStats, setDataStats] = useState<string>("");

  const [toolText, setToolText] = useState("");
  const [sumStyle, setSumStyle] = useState<"concise" | "detailed" | "bullets">("bullets");
  const [targetLang, setTargetLang] = useState("Hindi");
  const [toolOutput, setToolOutput] = useState("");

  const runSandbox = async () => {
    setRunning(true);
    setSbErr(null);
    try {
      const res = await apiFetch<{ stdout: string; stderr: string; duration_ms: number; success: boolean }>(
        "/api/sandbox/execute",
        { method: "POST", body: JSON.stringify({ code }) }
      );
      setSbOut(res);
    } catch (err) {
      setSbErr(err instanceof Error ? err.message : "Sandbox execution blocked");
      setSbOut(null);
    } finally {
      setRunning(false);
    }
  };

  const runCalculator = async () => {
    try {
      const res = await apiFetch<{ result: number }>("/api/tools/calculate", {
        method: "POST",
        body: JSON.stringify({ expression: calcExpr }),
      });
      setCalcRes(String(res.result));
    } catch (err) {
      setCalcRes(err instanceof Error ? err.message : "Invalid expression");
    }
  };

  const runAnalyzeData = async () => {
    try {
      const res = await apiFetch<Record<string, unknown>>("/api/tools/analyze-data", {
        method: "POST",
        body: JSON.stringify({ csv_text: csvText }),
      });
      setDataStats(JSON.stringify(res, null, 2));
    } catch (err) {
      setDataStats(err instanceof Error ? err.message : "Analysis error");
    }
  };

  const runSummarize = async () => {
    if (!toolText.trim()) return;
    const res = await apiFetch<{ summary: string }>("/api/tools/summarize", {
      method: "POST",
      body: JSON.stringify({ text: toolText, style: sumStyle, model_id: defaultModel, language }),
    });
    setToolOutput(res.summary);
  };

  const runTranslate = async () => {
    if (!toolText.trim()) return;
    const res = await apiFetch<{ translation: string }>("/api/tools/translate", {
      method: "POST",
      body: JSON.stringify({ text: toolText, target_language: targetLang, model_id: defaultModel }),
    });
    setToolOutput(res.translation);
  };

  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4 pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:p-6">
      <div className="mx-auto max-w-5xl space-y-6">
        <div>
          <h1 className="text-xl font-bold">Isolated Python Sandbox & AI Tools</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Safely execute Python in an AST-checked isolated environment, calculate expressions, analyze CSV metrics, summarize, and translate.
          </p>
        </div>

        {/* Python Sandbox */}
        <div className="rounded-2xl border border-slate-200 bg-white p-4 space-y-3 dark:border-slate-800 dark:bg-slate-950">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <Code2 className="h-4 w-4 text-emerald-500" />
              Python Code Sandbox (AST + Timeout Protected)
            </div>
            <button
              type="button"
              onClick={() => void runSandbox()}
              disabled={running}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {running ? "Executing..." : "Run Code"}
            </button>
          </div>

          <textarea
            rows={8}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50 p-3.5 font-mono text-xs text-slate-900 focus:border-emerald-500 focus:bg-white focus:outline-none"
          />

          {(sbOut || sbErr) && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 font-mono text-xs text-slate-800">
              <div className="mb-1 flex items-center gap-1.5 text-[11px] text-slate-500">
                <Terminal className="h-3.5 w-3.5 text-emerald-600" />
                {sbOut ? `Finished in ${sbOut.duration_ms}ms (success=${String(sbOut.success)})` : "Blocked"}
              </div>
              {sbErr && <div className="text-rose-600">{sbErr}</div>}
              {sbOut?.stdout && <pre className="whitespace-pre-wrap text-emerald-700">{sbOut.stdout}</pre>}
              {sbOut?.stderr && <pre className="whitespace-pre-wrap text-rose-600">{sbOut.stderr}</pre>}
            </div>
          )}
        </div>

        {/* Tools Grid */}
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl border border-slate-200 bg-white p-4 space-y-3 dark:border-slate-800 dark:bg-slate-950">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <Calculator className="h-4 w-4 text-indigo-500" />
              Safe Math Calculator
            </div>
            <div className="flex gap-2">
              <input
                value={calcExpr}
                onChange={(e) => setCalcExpr(e.target.value)}
                className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-xs dark:border-slate-800 dark:bg-slate-900"
              />
              <button
                type="button"
                onClick={() => void runCalculator()}
                className="rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white"
              >
                Compute
              </button>
            </div>
            {calcRes && (
              <div className="rounded-xl bg-indigo-500/10 px-3 py-2 font-mono text-sm font-bold text-indigo-600 dark:text-indigo-300">
                = {calcRes}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-4 space-y-3 dark:border-slate-800 dark:bg-slate-950">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <BarChart3 className="h-4 w-4 text-amber-500" />
                CSV Data Analyzer
              </div>
              <button
                type="button"
                onClick={() => void runAnalyzeData()}
                className="rounded-xl bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white"
              >
                Analyze Stats
              </button>
            </div>
            <textarea
              rows={4}
              value={csvText}
              onChange={(e) => setCsvText(e.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 p-2.5 font-mono text-xs dark:border-slate-800 dark:bg-slate-900"
            />
            {dataStats && (
              <pre className="max-h-40 overflow-auto rounded-xl border border-slate-200 bg-slate-50 p-2.5 font-mono text-[11px] text-slate-800">
                {dataStats}
              </pre>
            )}
          </div>
        </div>

        {/* Summarizer + Translator */}
        <div className="rounded-2xl border border-slate-200 bg-white p-4 space-y-3 dark:border-slate-800 dark:bg-slate-950">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <Sparkles className="h-4 w-4 text-violet-500" />
              Summarizer & Translator
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={sumStyle}
                onChange={(e) => setSumStyle(e.target.value as "concise" | "detailed" | "bullets")}
                className="rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-xs dark:border-slate-800 dark:bg-slate-900"
              >
                <option value="concise">Concise Summary</option>
                <option value="bullets">Bullet Points</option>
                <option value="detailed">Detailed Summary</option>
              </select>
              <button
                type="button"
                onClick={() => void runSummarize()}
                className="rounded-lg bg-violet-600 px-3 py-1 text-xs font-semibold text-white"
              >
                Summarize
              </button>
              <input
                value={targetLang}
                onChange={(e) => setTargetLang(e.target.value)}
                className="w-24 rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-xs dark:border-slate-800 dark:bg-slate-900"
              />
              <button
                type="button"
                onClick={() => void runTranslate()}
                className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1 text-xs font-semibold text-white"
              >
                <Languages className="h-3.5 w-3.5" /> Translate
              </button>
            </div>
          </div>
          <textarea
            rows={4}
            value={toolText}
            onChange={(e) => setToolText(e.target.value)}
            placeholder="Paste text or article here to summarize or translate..."
            className="w-full rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm dark:border-slate-800 dark:bg-slate-900"
          />
          {toolOutput && (
            <div className="whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm dark:border-slate-800 dark:bg-slate-900">
              {toolOutput}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
