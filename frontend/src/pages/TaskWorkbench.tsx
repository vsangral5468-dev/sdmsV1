import { useCallback, useEffect, useState } from "react";
import type { ToastFn } from "../types";
import { getMyTasks, type MyTask } from "../services/taskWorkbenchApi"; // Adjust import path if needed
import "./dak/DakRegister.css"; // Reusing existing styles

type Props = { toast: ToastFn };

export function TaskWorkbench({ toast }: Props) {
  const [tasks, setTasks] = useState<MyTask[]>([]);
  const [loading, setLoading] = useState(true);

  const loadTasks = useCallback(async () => {
    setLoading(true);
    try {
      const res = await getMyTasks();
      setTasks(res.items ?? []);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Failed to load tasks", "error");
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => { void Promise.resolve().then(loadTasks); }, [loadTasks]);

  return (
    <div className="dak-panel">
      <div className="dak-panel-head">
        <div>
          <h2>My Task Workbench (Inbox)</h2>
          <p>Tasks assigned to you that require action.</p>
        </div>
        <button className="dak-btn" onClick={() => void loadTasks()} disabled={loading}>Refresh</button>
      </div>

      {loading ? (
        <div className="dak-empty">Loading your tasks...</div>
      ) : tasks.length === 0 ? (
        <div className="dak-empty">🎉 Inbox zero! You have no pending tasks.</div>
      ) : (
        <div className="dak-table-wrap">
          <table className="dak-table">
            <thead>
              <tr>
                <th>DIARY NO</th>
                <th>SUBJECT</th>
                <th>INSTRUCTIONS</th>
                <th>ASSIGNED BY</th>
                <th>DUE DATE</th>
                <th>ACTION</th>
              </tr>
            </thead>
            <tbody>
              {tasks.map(task => (
                <tr key={task.task_id}>
                  <td><strong>{task.diary_number || "N/A"}</strong></td>
                  <td>{task.subject || "No Subject"}</td>
                  <td style={{ whiteSpace: "pre-wrap", maxWidth: "200px" }}>{task.instructions || "—"}</td>
                  <td>{task.assigned_by_username || "System"}</td>
                  <td>{task.due_at ? new Date(task.due_at).toLocaleDateString() : "—"}</td>
                  <td>
                    <button 
                      className="dak-btn dak-btn-primary" 
                      style={{ fontSize: "0.8rem", padding: "0.25rem 0.5rem" }}
                      onClick={() => toast(`Opening task ${task.diary_number}... (Next: Add Notes UI)`, "success")}
                    >
                      Open & Act
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}