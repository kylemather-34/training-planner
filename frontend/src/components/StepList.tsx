import type { RepeatBlockDisplay, StepDisplay } from '../lib/types'

const KIND_LABEL: Record<StepDisplay['kind'], string> = {
  warmup: 'Warm up',
  run: 'Run',
  recovery: 'Recovery',
  cooldown: 'Cool down',
}

function Step({ step }: { step: StepDisplay }) {
  return (
    <li className={`step step-${step.kind}`}>
      <span className="step-kind">{step.label || KIND_LABEL[step.kind]}</span>
      <span className="step-detail">{step.distance ?? step.duration}</span>
      <span className="step-pace">{step.pace}</span>
    </li>
  )
}

export function StepList({ steps }: { steps: Array<StepDisplay | RepeatBlockDisplay> }) {
  return (
    <ul className="step-list">
      {steps.map((s, i) =>
        s.kind === 'repeat' ? (
          <li key={i} className="step-repeat">
            <span className="repeat-count">{s.count}×</span>
            <ul className="step-list">
              {s.steps.map((inner, j) => <Step key={j} step={inner} />)}
            </ul>
          </li>
        ) : (
          <Step key={i} step={s} />
        ),
      )}
    </ul>
  )
}
