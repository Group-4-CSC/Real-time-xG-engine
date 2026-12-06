import test from 'node:test'
import assert from 'node:assert/strict'
import { getMatches, signIn, registerAccount } from './api.js'
import { sampleShots } from './data/mockShots.js'

test('uses mock match data by default while matches endpoint is unavailable', async () => {
  const matches = await getMatches()
  assert.equal(matches.length, 1)
  assert.equal(matches[0].match_id, 'M1')
  assert.deepEqual(matches[0].teams, ['Farmingdale State', 'Adelphi'])
  assert.equal(matches[0].shots.length, sampleShots.length)
})

test('returns independent mock shot objects', async () => {
  const matches = await getMatches()
  matches[0].shots[0].player = 'Changed'
  const again = await getMatches()
  assert.equal(again[0].shots[0].player, sampleShots[0].player)
})

test('can request the backend matches endpoint when it becomes available', async () => {
  const originalFetch = globalThis.fetch
  let calledUrl
  let calledOptions
  globalThis.fetch = async (url, options) => {
    calledUrl = url
    calledOptions = options
    return { ok: true, json: async () => [{ match_id: 'M2' }] }
  }
  try {
    assert.deepEqual(await getMatches({ useMock: false, token: 'signed-token' }), [{ match_id: 'M2' }])
    assert.equal(calledUrl, 'http://localhost:8000/api/matches/')
    assert.equal(calledOptions.headers.Authorization, 'Bearer signed-token')
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('signIn posts email and password and returns the bearer token session', async () => {
  const originalFetch = globalThis.fetch
  let called
  globalThis.fetch = async (url, options) => {
    called = { url, options }
    return {
      ok: true,
      json: async () => ({
        token: 'signed-token',
        expires_in: 28800,
        user: { email: 'coach@example.com' },
      }),
    }
  }
  try {
    const session = await signIn('coach@example.com', 'correct horse')
    assert.equal(called.url, 'http://localhost:8000/api/auth/login/')
    assert.equal(called.options.method, 'POST')
    assert.deepEqual(
      JSON.parse(called.options.body),
      { email: 'coach@example.com', password: 'correct horse' },
    )
    assert.equal(session.token, 'signed-token')
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('signIn exposes a generic credential error without accepting fake email syntax', async () => {
  const originalFetch = globalThis.fetch
  globalThis.fetch = async () => ({
    ok: false,
    status: 401,
    json: async () => ({ detail: 'Invalid email or password.' }),
  })
  try {
    await assert.rejects(
      signIn('fake@example.com', 'anything'),
      error => error.status === 401 && error.message === 'Invalid email or password.',
    )
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('registration posts email and password and returns an authenticated session', async () => {
  const originalFetch = globalThis.fetch
  let called
  globalThis.fetch = async (url, options) => {
    called = { url, options }
    return { ok: true, status: 201, json: async () => ({ token: 'signed-token', expires_in: 28800, user: { email: 'coach@example.com' } }) }
  }
  try {
    const session = await registerAccount({ email: ' coach@example.com ', password: 'test-password' })
    assert.equal(session.token, 'signed-token')
    assert.equal(called.url, 'http://localhost:8000/api/auth/register/')
    assert.equal(called.options.method, 'POST')
    assert.deepEqual(JSON.parse(called.options.body), {
      email: 'coach@example.com', password: 'test-password',
    })
  } finally {
    globalThis.fetch = originalFetch
  }
})
