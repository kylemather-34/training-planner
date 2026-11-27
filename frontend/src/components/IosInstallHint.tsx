import { useEffect, useState } from 'react'

const DISMISSED_KEY = 'rp_ios_install_hint_dismissed'

function isIos(): boolean {
  const ua = window.navigator.userAgent
  const isIphoneOrIpad = /iPad|iPhone|iPod/.test(ua)
  // iPadOS 13+ reports as "MacIntel" with a desktop-class UA by default.
  const isIpadOsMasqueradingAsMac =
    navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1
  return (isIphoneOrIpad || isIpadOsMasqueradingAsMac) && !('MSStream' in window)
}

function isSafari(): boolean {
  const ua = window.navigator.userAgent
  return ua.includes('Safari') && !ua.includes('CriOS') && !ua.includes('FxiOS')
}

function isStandalone(): boolean {
  // non-standard, but the only way iOS exposes "already installed to the home screen"
  return (window.navigator as { standalone?: boolean }).standalone === true
}

function dismissed(): boolean {
  try {
    return localStorage.getItem(DISMISSED_KEY) === '1'
  } catch {
    return false
  }
}

export function IosInstallHint() {
  const [show, setShow] = useState(false)

  useEffect(() => {
    setShow(isIos() && isSafari() && !isStandalone() && !dismissed())
  }, [])

  function dismiss() {
    setShow(false)
    try {
      localStorage.setItem(DISMISSED_KEY, '1')
    } catch {
      // private browsing or storage disabled - the hint just reappears next visit
    }
  }

  if (!show) return null

  return (
    <div className="ios-install-hint">
      <p>
        Install RunPlanner: tap the <strong>Share</strong> icon in Safari's toolbar, then{' '}
        <strong>Add to Home Screen</strong>.
      </p>
      <button
        className="ios-install-hint-dismiss"
        onClick={dismiss}
        aria-label="Dismiss install hint"
      >
        ×
      </button>
    </div>
  )
}
