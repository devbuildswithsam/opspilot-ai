import { useState } from 'react'

import {
  isRunning,
  useInvestigations,
  useRetryInvestigation,
  useStartInvestigation,
} from '../../hooks/useInvestigations'
import type { Investigation, JobStep, StepStatus } from '../../types/investigation'
import { formatTime } from '../../utils/format'
import { ActionsPanel } from './ActionsPanel'
import { FeedbackSummary } from './FeedbackPanel'
import { ReportView } from './ReportView'

const STEP_LABELS: Record<string, string> = {
  collect: 'Collect the incident data',
  search_knowledge: 'Search the knowledge base',
  similar_incidents: 'Find similar past incidents',
  preprocess: 'Build the redacted evidence summary',
  analyse: 'Ask the AI model',
  validate: 'Check the answer and its citations',
  report: 'Save the report',
}

const STEP_ICONS: Record<StepStatus, string> = {
  pending: '○',
  running: '◐',
  succeeded: '✓',
  failed: '✗',
}

/**
 * The Investigations tab: start the AI analysis, follow its steps live, read
 * the report, decide on the suspected causes and approve drafted actions.
 * Earlier investigations stay available, to compare models and prompts.
 */
export function InvestigationsTab({ incidentId }: { incidentId: number }) {
  const investigations = useInvestigations(incidentId)
  const start = useStartInvestigation(incidentId)
  const [selectedId, setSelectedId] = useState<number | null>(null)

  const list = investigations.data ?? []
  const selected = list.find((i) => i.id === selectedId) ?? list[0]
  const running = list.some(isRunning)

  return (
    <div className="investigations">
      <div className="investigations__bar">
        <button
          type="button"
          disabled={running || start.isPending}
          onClick={() =>
            start.mutate(undefined, { onSuccess: (created) => setSelectedId(created.id) })
          }
        >
          {running ? 'Investigation running…' : 'Investigate'}
        </button>
        <span className="muted">
          The AI reads the redacted evidence, related SOPs and similar past incidents, and suggests
          causes. You decide.
        </span>
      </div>
      {start.isError && (
        <p role="alert" className="form-error">
          {start.error.message}
        </p>
      )}

      {investigations.isPending && <p role="status">Loading investigations…</p>}
      {investigations.isError && (
        <div role="alert" className="panel panel--error">
          Could not load the investigations: {investigations.error.message}
        </div>
      )}
      {investigations.isSuccess && list.length === 0 && (
        <p className="muted">No investigations yet. Upload logs, then press Investigate.</p>
      )}

      {selected && (
        <>
          {list.length > 1 && (
            <div className="form-field investigations__history">
              <label htmlFor="investigation-select">Report history</label>
              <select
                id="investigation-select"
                value={selected.id}
                onChange={(event) => setSelectedId(Number(event.target.value))}
              >
                {list.map((i) => (
                  <option key={i.id} value={i.id}>
                    #{i.id} · {formatTime(i.created_at)} · {i.model ?? 'model pending'} ·{' '}
                    {i.prompt_version} · {i.status ?? 'unknown'}
                  </option>
                ))}
              </select>
            </div>
          )}
          <InvestigationView investigation={selected} />
        </>
      )}
      <FeedbackSummary />
    </div>
  )
}

function InvestigationView({ investigation }: { investigation: Investigation }) {
  const retry = useRetryInvestigation(investigation.incident_id)
  const report = investigation.report

  return (
    <section aria-label={`Investigation ${investigation.id}`}>
      <h2>
        Investigation #{investigation.id}{' '}
        <span className="muted">
          started {formatTime(investigation.created_at)} by {investigation.created_by}
        </span>
      </h2>

      {!report && <Steps steps={investigation.steps} />}

      {investigation.status === 'failed' && (
        <div role="alert" className="panel panel--error">
          <p>The investigation failed: {investigation.error}</p>
          {investigation.job_id !== null && (
            <button
              type="button"
              disabled={retry.isPending}
              onClick={() => investigation.job_id !== null && retry.mutate(investigation.job_id)}
            >
              {retry.isPending ? 'Retrying…' : 'Retry'}
            </button>
          )}
          {retry.isError && <p className="form-error">{retry.error.message}</p>}
        </div>
      )}

      {report && (
        <>
          <details className="investigation__steps">
            <summary>How it ran ({investigation.steps.length} steps)</summary>
            <Steps steps={investigation.steps} />
          </details>
          <ReportView investigation={investigation} report={report} />
        </>
      )}

      <ActionsPanel
        incidentId={investigation.incident_id}
        investigationId={report ? investigation.id : null}
      />
    </section>
  )
}

function Steps({ steps }: { steps: JobStep[] }) {
  return (
    <ol className="steps" aria-label="Investigation steps">
      {steps.map((step) => (
        <li key={step.position} className={`steps__item steps__item--${step.status}`}>
          <span aria-hidden="true">{STEP_ICONS[step.status]}</span>{' '}
          <strong>{STEP_LABELS[step.name] ?? step.name}</strong>{' '}
          <span className="muted">({step.status})</span>
          {step.message && <p className="steps__message muted">{step.message}</p>}
        </li>
      ))}
    </ol>
  )
}
