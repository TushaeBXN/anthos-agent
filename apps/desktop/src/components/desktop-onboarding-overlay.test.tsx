import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'

import { $desktopOnboarding, type DesktopOnboardingState, type OnboardingContext } from '@/store/onboarding'
import type { OAuthProvider } from '@/types/anthos'

import { Picker } from './desktop-onboarding-overlay'

function provider(id: string, name = id): OAuthProvider {
  return {
    cli_command: `anthos login ${id}`,
    docs_url: `https://example.com/${id}`,
    flow: 'pkce',
    id,
    name,
    status: { logged_in: false }
  }
}

function setProviders(providers: OAuthProvider[]) {
  $desktopOnboarding.set({
    configured: false,
    flow: { status: 'idle' },
    mode: 'oauth',
    providers,
    reason: null,
    requested: false,
    firstRunSkipped: false,
    manual: false,
    localEndpoint: false
  } satisfies DesktopOnboardingState)
}

const ctx: OnboardingContext = { requestGateway: async () => undefined as never }

afterEach(() => {
  cleanup()

  try {
    window.localStorage.clear()
  } catch {
    // jsdom localStorage should always be present; ignore if not.
  }

  $desktopOnboarding.set({
    configured: null,
    flow: { status: 'idle' },
    mode: 'oauth',
    providers: null,
    reason: null,
    requested: false,
    firstRunSkipped: false,
    manual: false,
    localEndpoint: false
  })
})

describe('onboarding Picker', () => {
  it('leads with open models and does not offer Anthos Portal', () => {
    setProviders([provider('anthropic', 'Anthropic Claude'), provider('anthos', 'Anthos Portal')])
    render(<Picker ctx={ctx} />)

    expect(screen.getByText('Open models')).toBeTruthy()
    expect(screen.getByText('Anthropic API Key')).toBeTruthy()
    expect(screen.queryByText('Anthos Portal')).toBeNull()
  })

  it('opens the local runtime choices from the open models row', () => {
    setProviders([provider('anthropic', 'Anthropic Claude')])
    render(<Picker ctx={ctx} />)

    fireEvent.click(screen.getByRole('button', { name: /^Open models/ }))

    for (const name of ['Ollama', 'LM Studio', 'MLX server', 'llama.cpp']) {
      expect(screen.getByText(name)).toBeTruthy()
    }

    expect(screen.getByRole('button', { name: 'Find models' })).toBeTruthy()
  })

  it('offers "choose later" on first run and persists the skip', () => {
    setProviders([provider('anthropic', 'Anthropic Claude')])
    render(<Picker ctx={ctx} />)

    const skip = screen.getByRole('button', { name: "I'll choose a provider later" })

    fireEvent.click(skip)

    expect($desktopOnboarding.get().firstRunSkipped).toBe(true)
    expect(window.localStorage.getItem('anthos-onboarding-skipped-v1')).toBe('1')
  })

  it('hides "choose later" in manual (add-provider) mode', () => {
    setProviders([provider('anthropic', 'Anthropic Claude')])
    $desktopOnboarding.set({ ...$desktopOnboarding.get(), manual: true })
    render(<Picker ctx={ctx} />)

    expect(screen.queryByRole('button', { name: "I'll choose a provider later" })).toBeNull()
  })
})
