"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { apiClient } from "@/lib/api-client";
import { GitPullRequest, ShieldAlert, Cpu, CheckCircle2, UserCheck, AlertTriangle } from "lucide-react";

export default function PRsDashboardPage() {
  const [riskByPr, setRiskByPr] = useState<Record<string, any>>({});
  const { data: prs, isLoading } = useQuery({
    queryKey: ["prs-risk-list"],
    queryFn: async () => {
      const [{ data: pullRequests }, { data: repos }] = await Promise.all([
        apiClient.get("/github/pull-requests"),
        apiClient.get("/github/repos"),
      ]);
      const repoById = new Map(repos.map((r: any) => [r.id, r.full_name]));
      return pullRequests.map((p: any) => ({
        id: p.id, number: p.number, title: p.title, state: p.state,
        repo: repoById.get(p.repo_id) || "Repository",
        author: p.author, additions: p.additions, deletions: p.deletions,
        changedFiles: p.changed_files, touchedServices: [], databasesAtRisk: [],
        suggestedReviewers: [],
      }));
    },
  });

  const analyzeRisk = async (pr: any) => {
    const { data } = await apiClient.post("/agents/pr-risk/analyze", {
      pr_id: "PR-" + pr.number, repo_name: pr.repo, pr_title: pr.title,
      author_email: pr.author, additions: pr.additions, deletions: pr.deletions,
      changed_files: pr.changedFiles, commit_shas: [],
    });
    setRiskByPr((current) => ({ ...current, [pr.id]: data }));
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <GitPullRequest className="h-6 w-6 text-indigo-400" />
          Pull Request Risk & Blast Radius Intelligence
        </h1>
        <p className="text-sm text-slate-400 mt-1">
          LangGraph AI Agent synthesizing Neo4j Knowledge Graph blast radius, code churn, and reviewer matching.
        </p>
      </div>

      <div className="space-y-4">
        {prs?.map((pr: any) => (
          <div
            key={pr.id}
            className="bg-slate-900/80 border border-slate-800 p-6 rounded-2xl space-y-4 hover:border-indigo-500/50 transition-all"
          >
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="space-y-1">
                <div className="flex items-center gap-3">
                  <span className="text-xs font-bold text-indigo-400 font-mono">PR-{pr.number}</span>
                  <span className="text-xs text-slate-400 font-mono">{pr.repo}</span>
                </div>
                <h3 className="font-bold text-white text-lg">{pr.title}</h3>
                <p className="text-xs text-slate-400">Author: <span className="text-slate-300 font-mono">{pr.author}</span></p>
              </div>

              <div className="flex items-center gap-3">
                <div
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold border flex items-center gap-1.5 ${
                    riskByPr[pr.id]?.risk_level === "HIGH"
                      ? "bg-rose-500/10 text-rose-400 border-rose-500/30"
                      : "bg-emerald-500/10 text-emerald-400 border-emerald-500/30"
                  }`}
                >
                  <ShieldAlert className="h-4 w-4" />
                  {riskByPr[pr.id] ? riskByPr[pr.id].risk_score + " RISK (" + riskByPr[pr.id].risk_level + ")" : "Not assessed"}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-3 border-t border-slate-800/80 text-xs">
              <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 space-y-1">
                <span className="text-slate-400 font-semibold flex items-center gap-1.5">
                  <Cpu className="h-3.5 w-3.5 text-indigo-400" />
                  Neo4j Blast Radius
                </span>
                <p className="text-slate-300 font-mono">Services: {riskByPr[pr.id]?.evidence?.map((e: any) => e.detail).join("; ") || "Analyze PR to retrieve graph evidence"}</p>
                <p className="text-amber-400 font-mono">Suggested reviewers: {riskByPr[pr.id]?.suggested_reviewers?.join(", ") || "Not assessed"}</p>
              </div>

              <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 space-y-1">
                <span className="text-slate-400 font-semibold flex items-center gap-1.5">
                  <GitPullRequest className="h-3.5 w-3.5 text-purple-400" />
                  Code Churn Metrics
                </span>
                <p className="text-emerald-400 font-mono">+{pr.additions} Additions</p>
                <p className="text-rose-400 font-mono">-{pr.deletions} Deletions across {pr.changedFiles} files</p>
              </div>

              <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 space-y-1">
                <span className="text-slate-400 font-semibold flex items-center gap-1.5">
                  <UserCheck className="h-3.5 w-3.5 text-emerald-400" />
                  Suggested Reviewers
                </span>
                <button onClick={() => analyzeRisk(pr)} className="text-indigo-300 font-mono hover:text-white">Analyze PR risk</button>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
