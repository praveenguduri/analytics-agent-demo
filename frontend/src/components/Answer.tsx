import { AlertTriangle, BookOpen, CheckCircle2, Database } from "lucide-react";

import type { AgentResponse } from "../api/types";
import { Chart } from "./Chart";

interface AnswerProps {
  response: AgentResponse;
  durationMs?: number;
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "number") {
    return new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(value);
  }
  return String(value);
}

function columnLabel(value: string): string {
  return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function Answer({ response, durationMs }: AnswerProps) {
  const columns = response.rows.length ? Object.keys(response.rows[0]) : [];
  const isBlocked = response.intent === "unsafe";

  return (
    <article className={`answer ${isBlocked ? "answer-blocked" : ""}`}>
      <header className="answer-header">
        <span className={`intent-mark intent-${response.intent}`}>
          {isBlocked ? <AlertTriangle size={16} /> : <CheckCircle2 size={16} />}
          {isBlocked ? "Request blocked" : response.intent}
        </span>
        <span className="answer-meta">
          {response.rows.length ? `${response.rows.length} rows` : "No data query"}
          {durationMs !== undefined ? ` · ${(durationMs / 1000).toFixed(1)}s` : ""}
        </span>
      </header>

      <p className="answer-copy">{response.answer}</p>

      {response.disclosures.length > 0 && (
        <div className="disclosures">
          <BookOpen size={16} />
          <div>
            {response.disclosures.map((disclosure) => (
              <p key={disclosure}>{disclosure}</p>
            ))}
          </div>
        </div>
      )}

      {response.chart && !isBlocked && <Chart chart={response.chart} />}

      {response.rows.length > 0 && (
        <div className="result-table-wrap">
          <div className="result-caption">
            <Database size={15} />
            Governed query result
          </div>
          <table className="result-table">
            <thead>
              <tr>
                {columns.map((column) => <th key={column}>{columnLabel(column)}</th>)}
              </tr>
            </thead>
            <tbody>
              {response.rows.slice(0, 12).map((row, index) => (
                <tr key={index}>
                  {columns.map((column) => <td key={column}>{formatValue(row[column])}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
          {response.rows.length > 12 && (
            <div className="table-foot">Showing 12 of {response.rows.length} rows</div>
          )}
        </div>
      )}
    </article>
  );
}
