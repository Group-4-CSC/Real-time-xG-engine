import { useEffect, useRef, useState } from 'react'
import './App.css'
import Login from './pages/Login.jsx'
import Register from './pages/Register.jsx'
import Dashboard from './pages/Dashboard.jsx'
import UploadCSV from './pages/UploadCSV.jsx'
import MatchSummary from './components/MatchSummary.jsx'
import ShotMap from './components/ShotMap.jsx'
import { sampleShots } from './data/mockShots.js'
import { parseCsvWithErrors } from './utils/csv.js'
import { getMatches, signIn } from './api.js'
import { loadMatchShots } from './utils/matchLoader.js'

export default function App() {
  const [page, setPage] = useState(() => sessionStorage.getItem('xg_access_token') ? 'dashboard' : 'login')
  const [email, setEmail] = useState(() => sessionStorage.getItem('xg_user_email') || '')
  const [password, setPassword] = useState('')
  const [loginError, setLoginError] = useState('')
  const [loginLoading, setLoginLoading] = useState(false)
  const [authToken, setAuthToken] = useState(() => sessionStorage.getItem('xg_access_token') || '')
  const [workspaceMode, setWorkspaceMode] = useState(() => sessionStorage.getItem('xg_access_token') ? 'authenticated' : 'none')
  const [shots, setShots] = useState([])
  const [dataSource, setDataSource] = useState('demo')
  const [matchesLoading, setMatchesLoading] = useState(false)
  const [matchesError, setMatchesError] = useState('')
  const [reloadCount, setReloadCount] = useState(0)
  const importedCsv = useRef(false)
  const [team, setTeam] = useState('Farmingdale State')
  const [preview, setPreview] = useState(null)
  const [fileName, setFileName] = useState('')
  const [uploadError, setUploadError] = useState('')
  const [uploadRowErrors, setUploadRowErrors] = useState([])
  const [notice, setNotice] = useState('')
  const teams = [...new Set(shots.map(s => s.team).filter(Boolean))]
  const useLiveMatches = import.meta.env.VITE_MATCHES_SOURCE === 'api'

  useEffect(() => {
    if (workspaceMode === 'none') return
    let active = true
    async function loadMatches() {
      setMatchesLoading(true)
      setMatchesError('')
      const authenticatedLiveMatches = useLiveMatches && workspaceMode === 'authenticated' && Boolean(authToken)
      const result = await loadMatchShots({
        useLiveMatches: authenticatedLiveMatches,
        fetchMatches: options => getMatches({ ...options, token: authToken }),
      })
      if (!active || importedCsv.current) return
      setShots(result.shots)
      setMatchesError(result.error)
      setDataSource(result.source)
      setTeam(current => result.shots.some(shot => shot.team === current) ? current : result.shots[0]?.team || '')
      setMatchesLoading(false)
    }
    loadMatches()
    return () => { active = false }
  }, [reloadCount, useLiveMatches, workspaceMode, authToken])

  function navTo(target) { setNotice(''); setPage(target) }
  function acceptSession(session) {
    if (typeof session?.token !== 'string' || !session.token || typeof session?.user?.email !== 'string' || !session.user.email) {
      throw new Error('The server did not return a valid login session.')
    }
    importedCsv.current = false
    setShots([])
    setMatchesError('')
    setDataSource('demo')
    setLoginError('')
    sessionStorage.setItem('xg_access_token', session.token)
    sessionStorage.setItem('xg_user_email', session.user.email)
    setEmail(session.user.email)
    setAuthToken(session.token)
    setWorkspaceMode('authenticated')
    setPassword('')
    setPage('dashboard')
  }
  async function login(e) {
    e.preventDefault()
    if (!email.trim() || !password) return setLoginError('Enter an email and password.')
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return setLoginError('Enter a valid email address.')
    setLoginError('')
    setLoginLoading(true)
    try {
      const session = await signIn(email, password)
      acceptSession(session)
    } catch (error) {
      sessionStorage.removeItem('xg_access_token')
      sessionStorage.removeItem('xg_user_email')
      setAuthToken('')
      setLoginError(error.status === 401 ? 'Invalid email or password.' : error.message)
    } finally {
      setLoginLoading(false)
    }
  }
  function openDemo() {
    sessionStorage.removeItem('xg_access_token')
    sessionStorage.removeItem('xg_user_email')
    setEmail('')
    setAuthToken('')
    setWorkspaceMode('demo')
    setLoginError('')
    setPage('dashboard')
  }
  function logout() {
    sessionStorage.removeItem('xg_access_token')
    sessionStorage.removeItem('xg_user_email')
    importedCsv.current = false
    setShots([])
    setPreview(null)
    setDataSource('demo')
    setMatchesError('')
    setEmail('')
    setAuthToken('')
    setWorkspaceMode('none')
    setPassword('')
    navTo('login')
  }
  async function loadFile(file) {
    if (!file) return
    setUploadError(''); setUploadRowErrors([]); setPreview(null)
    if (!file.name.toLowerCase().endsWith('.csv')) return setUploadError('Please choose a .csv file.')
    if (file.size > 10 * 1024 * 1024) return setUploadError('File must be under 10 MB.')
    try {
      const { shots: validShots, errors } = parseCsvWithErrors(await file.text())
      setFileName(file.name)
      setUploadRowErrors(errors)
      if (!errors.length) setPreview(validShots)
    } catch (e) { setUploadError(e.message) }
  }
  function importPreview() {
    if (!preview) return
    importedCsv.current = true
    setShots(preview)
    setDataSource('csv')
    setMatchesLoading(false)
    setMatchesError('')
    if (!preview.some(s => s.team === team)) setTeam(preview[0]?.team || '')
    setNotice(`${preview.length} shots imported into this local demo.`)
    setPage('dashboard')
  }
  function loadSample() {
    setPreview(sampleShots); setFileName('sample_shots.csv'); setUploadError(''); setUploadRowErrors([])
  }

  if (page === 'register') return <Register
    onBack={() => setPage('login')}
    onSuccess={acceptSession}
  />

  if (page === 'login') return <Login
    email={email} setEmail={setEmail} password={password} setPassword={setPassword}
    loginError={loginError} loginLoading={loginLoading} onLogin={login} onDemo={openDemo}
    onRegister={() => { setPassword(''); setLoginError(''); setPage('register') }}
  />

  return <div className="app-shell">
    <aside className="sidebar"><div className="brand">◉ xG <strong>Insights</strong></div><span className="nav-heading">WORKSPACE</span><nav><button className={page === 'dashboard' ? 'active' : ''} onClick={() => navTo('dashboard')}>Dashboard</button><button className={page === 'matchsummary' ? 'active' : ''} onClick={() => navTo('matchsummary')}>Match Summary</button><button className={page === 'shotmap' ? 'active' : ''} onClick={() => navTo('shotmap')}>Shot Map</button><button className={page === 'upload' ? 'active' : ''} onClick={() => navTo('upload')}>Upload CSV</button></nav><div className="side-bottom">{workspaceMode === 'demo' ? 'Demo workspace · no account required' : email} <button onClick={logout}>{workspaceMode === 'demo' ? 'Exit workspace' : 'Log out'}</button></div></aside>
    <div className="workspace"><header><span>xG Insights › {{ upload: 'Upload CSV', matchsummary: 'Match Summary', shotmap: 'Shot Map' }[page] ?? 'Dashboard'}</span><strong>MATCH ANALYTICS</strong></header>
      <div className="data-status" role="status">
        <span>{matchesLoading && !importedCsv.current ? 'Loading match data…' : dataSource === 'api' ? 'Live API match data' : dataSource === 'csv' ? 'Uploaded CSV data' : 'Sample match data (demo)'}</span>
        {useLiveMatches && <button className="text-button" onClick={() => { importedCsv.current = false; setReloadCount(count => count + 1) }} disabled={matchesLoading}>Retry API</button>}
      </div>
      {matchesError && <div className="error" role="alert">{matchesError}</div>}
      {page === 'matchsummary' ? <MatchSummary shots={shots} homeTeam={team} authToken={authToken} onBack={() => navTo('dashboard')} onOpenShotMap={() => navTo('shotmap')} />
        : page === 'shotmap' ? <ShotMap shots={shots} homeTeam={team} onBack={() => navTo('dashboard')} />
        : page === 'dashboard' ? <Dashboard shots={shots} team={team} teams={teams} dataSource={dataSource} onTeamChange={setTeam} notice={notice} onUpload={() => navTo('upload')} />
        : <UploadCSV preview={preview} fileName={fileName} uploadError={uploadError} uploadRowErrors={uploadRowErrors}
            onBack={() => navTo('dashboard')} onFile={loadFile} onSample={loadSample} onImport={importPreview} />}
    </div>
  </div>
}
