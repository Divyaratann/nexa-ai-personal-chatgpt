"use client";

import React, { useState } from "react";
import { Check, Copy, Play, Terminal } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface SandboxResult {
  success: boolean;
  stdout: string;
  stderr: string;
  duration_ms: number;
}

function CodeBlock({ language, code }: { language: string; code: string }) {
  const [copied, setCopied] = useState(false);
  const [running, setRunning] = useState(false);
  const [output, setOutput] = useState<SandboxResult | null>(null);
  const [runErr, setRunErr] = useState<string | null>(null);

  const isPython = ["python", "py"].includes(language.toLowerCase());

  const handleCopy = async () => {
    await navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const handleRunPython = async () => {
    setRunning(true);
    setRunErr(null);
    try {
      const res = await apiFetch<SandboxResult>("/api/sandbox/execute", {
        method: "POST",
        body: JSON.stringify({ code }),
      });
      setOutput(res);
    } catch (e) {
      setRunErr(e instanceof Error ? e.message : "Sandbox error");
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-slate-200 bg-slate-50 text-slate-900 shadow-xs">
      <div className="flex items-center justify-between border-b border-slate-200 bg-slate-100 px-3 py-1.5 text-xs text-slate-600">
        <span className="font-mono uppercase tracking-wide">{language || "code"}</span>
        <div className="flex items-center gap-2">
          {isPython && (
            <button
              type="button"
              onClick={handleRunPython}
              disabled={running}
              className="inline-flex items-center gap-1 rounded-md bg-emerald-600 px-2 py-0.5 text-[11px] font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              <Play className="h-3 w-3" />
              {running ? "Running..." : "Run Python"}
            </button>
          )}
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-700 hover:bg-slate-50"
          >
            {copied ? <Check className="h-3 w-3 text-emerald-600" /> : <Copy className="h-3 w-3" />}
            {copied ? "Copied" : "Copy"}
          </button>
        </div>
      </div>
      <pre className="overflow-x-auto p-3.5 font-mono text-xs leading-relaxed text-slate-800">
        <code>{code}</code>
      </pre>
      {(output || runErr) && (
        <div className="border-t border-slate-200 bg-white p-3 font-mono text-xs">
          <div className="mb-1 flex items-center gap-1.5 text-[11px] text-slate-500">
            <Terminal className="h-3.5 w-3.5 text-emerald-600" />
            <span>Sandbox Output {output ? `(${output.duration_ms}ms)` : ""}</span>
          </div>
          {runErr && <div className="text-rose-600">{runErr}</div>}
          {output?.stdout && <pre className="whitespace-pre-wrap text-emerald-700">{output.stdout}</pre>}
          {output?.stderr && <pre className="whitespace-pre-wrap text-rose-600">{output.stderr}</pre>}
          {output && !output.stdout && !output.stderr && (
            <span className="text-slate-500">(Completed with no output)</span>
          )}
        </div>
      )}
    </div>
  );
}

function renderInline(text: string): React.ReactNode[] {
  const parts: React.ReactNode[] = [];
  const tokenRegex = /(\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|`([^`]+)`|\*\*([^*]+)\*\*|\*([^*]+)\*)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let keyIdx = 0;

  while ((match = tokenRegex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    if (match[2] && match[3]) {
      parts.push(
        <a
          key={keyIdx++}
          href={match[3]}
          target="_blank"
          rel="noopener noreferrer"
          className="font-medium text-indigo-500 underline decoration-indigo-400/50 underline-offset-2 hover:text-indigo-400"
        >
          {match[2]}
        </a>
      );
    } else if (match[4]) {
      parts.push(
        <code
          key={keyIdx++}
          className="rounded bg-slate-200/80 px-1.5 py-0.5 font-mono text-[0.85em] text-indigo-700 dark:bg-slate-800 dark:text-indigo-300"
        >
          {match[4]}
        </code>
      );
    } else if (match[5]) {
      parts.push(
        <strong key={keyIdx++} className="font-semibold">
          {match[5]}
        </strong>
      );
    } else if (match[6]) {
      parts.push(
        <em key={keyIdx++} className="italic">
          {match[6]}
        </em>
      );
    }
    lastIndex = tokenRegex.lastIndex;
  }

  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }
  return parts;
}

export default function MarkdownRenderer({ content }: { content: string }) {
  const segments = content.split(/(```[a-zA-Z0-9_-]*\n[\s\S]*?```)/g);

  return (
    <div className="space-y-2 text-sm leading-relaxed">
      {segments.map((segment, segIdx) => {
        if (segment.startsWith("```") && segment.endsWith("```")) {
          const firstNewline = segment.indexOf("\n");
          const lang = firstNewline > 3 ? segment.slice(3, firstNewline).trim() : "";
          const code = firstNewline !== -1 ? segment.slice(firstNewline + 1, -3).trimEnd() : segment.slice(3, -3);
          return <CodeBlock key={segIdx} language={lang} code={code} />;
        }

        const lines = segment.split("\n");
        return (
          <div key={segIdx} className="space-y-1.5">
            {lines.map((line, lineIdx) => {
              const trimmed = line.trim();
              if (!trimmed) return <div key={lineIdx} className="h-1" />;
              if (trimmed.startsWith("### ")) {
                return (
                  <h3 key={lineIdx} className="pt-2 text-base font-semibold text-slate-900 dark:text-slate-100">
                    {renderInline(trimmed.slice(4))}
                  </h3>
                );
              }
              if (trimmed.startsWith("## ")) {
                return (
                  <h2 key={lineIdx} className="pt-2 text-lg font-bold text-slate-900 dark:text-slate-50">
                    {renderInline(trimmed.slice(3))}
                  </h2>
                );
              }
              if (trimmed.startsWith("# ")) {
                return (
                  <h1 key={lineIdx} className="pt-2 text-xl font-bold text-slate-900 dark:text-white">
                    {renderInline(trimmed.slice(2))}
                  </h1>
                );
              }
              if (trimmed.startsWith("> ")) {
                return (
                  <blockquote
                    key={lineIdx}
                    className="border-l-4 border-indigo-500/70 bg-indigo-500/5 py-1 pl-3 italic text-slate-700 dark:text-slate-300"
                  >
                    {renderInline(trimmed.slice(2))}
                  </blockquote>
                );
              }
              if (/^[-*]\s+/.test(trimmed)) {
                return (
                  <div key={lineIdx} className="flex items-start gap-2 pl-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-indigo-500" />
                    <span>{renderInline(trimmed.replace(/^[-*]\s+/, ""))}</span>
                  </div>
                );
              }
              const numMatch = trimmed.match(/^(\d+)\.\s+(.*)$/);
              if (numMatch) {
                return (
                  <div key={lineIdx} className="flex items-start gap-2 pl-2">
                    <span className="font-semibold text-indigo-500">{numMatch[1]}.</span>
                    <span>{renderInline(numMatch[2])}</span>
                  </div>
                );
              }
              return <p key={lineIdx}>{renderInline(line)}</p>;
            })}
          </div>
        );
      })}
    </div>
  );
}
