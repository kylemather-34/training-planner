const STEPS = [
  {
    title: 'Built from your Strava history',
    body: "We read your recent runs to estimate your current fitness, so paces and volume start where you actually are, not a generic template.",
  },
  {
    title: 'Adapts as you train',
    body: 'Every sync checks what you completed vs. what was planned. Miss a stretch of sessions or run a strong race, and upcoming weeks adjust automatically.',
  },
  {
    title: 'On your watch, not just your phone',
    body: 'Export any workout as a .fit or .tcx file for Garmin or any watch, or connect Garmin once to push upcoming workouts automatically.',
  },
  {
    title: 'Installs like an app',
    body: "On iPhone, tap Share in Safari and “Add to Home Screen” for a full-screen, app-like experience — no App Store needed.",
  },
]

export function OnboardingTutorial({ onContinue }: { onContinue: () => void }) {
  return (
    <div className="screen">
      <h1>Welcome to RunPlanner</h1>
      <p className="subtitle">A quick look at how this works before we build your plan.</p>

      <ol className="tutorial-steps">
        {STEPS.map((step, i) => (
          <li key={step.title} className="tutorial-step">
            <span className="tutorial-step-number">{i + 1}</span>
            <div>
              <p className="tutorial-step-title">{step.title}</p>
              <p className="tutorial-step-body">{step.body}</p>
            </div>
          </li>
        ))}
      </ol>

      <button className="btn btn-primary" onClick={onContinue}>
        Let's build your plan
      </button>
    </div>
  )
}
