import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { IosInstallHint } from './IosInstallHint'

const IOS_SAFARI_UA =
  'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 ' +
  '(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1'
const ANDROID_CHROME_UA =
  'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) ' +
  'Chrome/120.0.0.0 Mobile Safari/537.36'

function stubNavigator(userAgent: string, standalone?: boolean) {
  Object.defineProperty(window.navigator, 'userAgent', { value: userAgent, configurable: true })
  Object.defineProperty(window.navigator, 'platform', { value: 'iPhone', configurable: true })
  Object.defineProperty(window.navigator, 'maxTouchPoints', { value: 5, configurable: true })
  Object.defineProperty(window.navigator, 'standalone', { value: standalone, configurable: true })
}

describe('IosInstallHint', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  afterEach(() => {
    localStorage.clear()
  })

  it('shows the hint on iOS Safari when not already installed', () => {
    stubNavigator(IOS_SAFARI_UA, false)
    render(<IosInstallHint />)
    expect(screen.getByText(/Add to Home Screen/)).toBeInTheDocument()
  })

  it('does not show on Android Chrome', () => {
    stubNavigator(ANDROID_CHROME_UA, undefined)
    render(<IosInstallHint />)
    expect(screen.queryByText(/Add to Home Screen/)).not.toBeInTheDocument()
  })

  it('does not show once already running as an installed standalone app', () => {
    stubNavigator(IOS_SAFARI_UA, true)
    render(<IosInstallHint />)
    expect(screen.queryByText(/Add to Home Screen/)).not.toBeInTheDocument()
  })

  it('dismissing hides it and it stays hidden on remount', async () => {
    stubNavigator(IOS_SAFARI_UA, false)
    const { unmount } = render(<IosInstallHint />)
    await userEvent.click(screen.getByLabelText('Dismiss install hint'))
    expect(screen.queryByText(/Add to Home Screen/)).not.toBeInTheDocument()

    unmount()
    render(<IosInstallHint />)
    expect(screen.queryByText(/Add to Home Screen/)).not.toBeInTheDocument()
  })
})
