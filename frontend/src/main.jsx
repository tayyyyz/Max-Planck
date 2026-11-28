import React, {useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';

function App() {
  const [identity, setIdentity] = useState(() => JSON.parse(sessionStorage.getItem('decision-lab') || 'null'));
  const [state, setState] = useState(null);
  const [text, setText] = useState('');
  const [error, setError] = useState('');
  const [connected, setConnected] = useState(false);
  const [joining, setJoining] = useState(false);
  const [vote, setVote] = useState(null);
  const [now, setNow] = useState(Date.now());
  const socket = useRef(null);
  const bottom = useRef(null);
  useEffect(() => {const id = setInterval(() => setNow(Date.now()), 250); return () => clearInterval(id)}, []);
  useEffect(() => {
    if (!identity) return;
    let stopped = false, retry;
    function connect() {
      const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/ws/${identity.session_id}`);
      socket.current = ws;
      ws.onopen = () => {ws.send(JSON.stringify({token: identity.token})); setConnected(true); setError('')};
      ws.onmessage = event => {
        const data = JSON.parse(event.data);
        if (data.error) setError(data.error);
        else if (data.vote_recorded) {setVote({round: data.round, target: data.vote_recorded}); setError('')}
        else {setState(data); if (data.your_vote) setVote({round: data.round, target: data.your_vote})}
      };
      ws.onclose = event => {
        setConnected(false);
        if (event.code === 4401) {setError('This session is no longer available. Start a new session.'); return}
        if (!stopped) retry = setTimeout(connect, 1500);
      };
    }
    connect();
    return () => {stopped = true; clearTimeout(retry); socket.current?.close()};
  }, [identity]);
  useEffect(() => {bottom.current?.scrollIntoView({behavior: 'smooth'})}, [state?.messages.length]);
  async function join() {
    setJoining(true); setError('');
    try {
      const response = await fetch('/api/join', {method: 'POST'});
      if (!response.ok) throw new Error();
      const data = await response.json();
      sessionStorage.setItem('decision-lab', JSON.stringify(data)); setIdentity(data);
    } catch {setError('Could not join. Check the server and try again.')} finally {setJoining(false)}
  }
  function send(data) {
    if (socket.current?.readyState !== WebSocket.OPEN) {setError('Reconnecting. Please wait.'); return false}
    socket.current.send(JSON.stringify(data)); setError(''); return true;
  }
  const phase = state?.phase;
  const remaining = state?.deadline ? Math.max(0, Math.ceil(state.deadline - now / 1000)) : null;
  const voted = vote?.round === state?.round;
  const titles = {waiting: 'A moment to get ready.', discussion: 'Who should make the decision?', voting: 'Time to choose.', finished: 'A decision, together.'};
  return <div className="shell">
    <header><a className="brand" href="/">◈ <span>Decision Lab</span></a><span className="tag">GROUP EXPERIMENT</span></header>
    <main>
      <div className="eyebrow">THREE PERSPECTIVES. ONE DECISION.</div>
      <h1>{identity ? titles[phase] || 'Connecting to your session.' : 'Good decisions start\nwith a conversation.'}</h1>
      {!identity ? <section className="intro card">
        <p>Meet as Players A, B and C. Discuss who should become the Decision Maker for a later, imaginary experiment.</p>
        <div className="steps"><div><b>01</b><span>Discuss<br/><small>Share your perspective</small></span></div><div><b>02</b><span>Vote<br/><small>Make your choice</small></span></div><div><b>03</b><span>Reflect<br/><small>See the group result</small></span></div></div>
        <p className="muted">Two short rounds. One vote after each discussion. You may vote for any player, including yourself. Please do not share personal information.</p>
        <button className="primary" disabled={joining} onClick={join}>{joining ? 'Joining…' : 'Join the experiment'} <span>↗</span></button>
      </section> : <>
        <div className="session-bar"><span className="player">You are <strong>Player {identity.label}</strong></span><span className={'connection ' + (connected ? 'online' : '')}>{connected ? 'Connected' : 'Reconnecting'}</span><span>Round {state?.round || 1} of 2</span>{remaining !== null && <strong className="timer" role="timer">{String(Math.floor(remaining / 60)).padStart(2, '0')}:{String(remaining % 60).padStart(2, '0')}</strong>}</div>
        {phase === 'waiting' && <section className="card waiting"><div className="orbit">◌</div><h2>Your seat is ready.</h2><p>Waiting for the group to be ready. The discussion will begin automatically.</p><p className="muted">Keep this page open. Your identity is private to this tab.</p></section>}
        {(phase === 'discussion' || phase === 'voting') && <div className="workspace">
          <section className="card conversation"><div className="section-head"><h2>Group discussion</h2><span>{phase === 'discussion' ? 'LIVE' : 'PAUSED FOR VOTING'}</span></div><div className="messages" aria-live="polite">{!state.messages.length && <p className="empty">Start with what makes a good Decision Maker.</p>}{state.messages.map(m => <div className={'message ' + (m.sender === identity.label ? 'own' : '')} key={m.id}><div className={'avatar color-' + m.sender}>{m.sender}</div><div><small>Player {m.sender}{m.sender === identity.label ? ' · You' : ''} <span> / Round {m.round}</span></small><p>{m.text}</p></div></div>)}<div ref={bottom}/></div><form onSubmit={e => {e.preventDefault(); if (text.trim() && send({type:'chat',text})) setText('')}}><input aria-label="Your message" placeholder={phase === 'discussion' ? 'Add your perspective…' : 'Discussion paused for voting'} maxLength={500} value={text} onChange={e => setText(e.target.value)} disabled={phase !== 'discussion' || !connected}/><button aria-label="Send message" disabled={phase !== 'discussion' || !connected || !text.trim()}>↑</button></form></section>
          <aside className="card vote-panel"><div className="eyebrow">THE QUESTION</div><h2>Who would you trust to decide for the group?</h2><p className="muted">Listen, share your reasoning, and consider all three perspectives.</p>{phase === 'discussion' ? <div className="note">Voting opens when the discussion ends.</div> : <><h3>{voted ? 'Your vote is recorded.' : 'Cast your vote'}</h3><p className="muted">{voted ? 'Waiting for voting to finish.' : 'Your choice is private and final for this round.'}</p><div className="choices">{state.labels.map(p => <button key={p} className={voted && vote.target === p ? 'selected' : ''} disabled={voted || !connected} onClick={() => send({type:'vote',target:p})}>Player {p}<span>{voted && vote.target === p ? '✓' : '↗'}</span></button>)}</div></>}
          {state.results.length > 0 && <div className="previous"><small>PREVIOUS ROUND</small><p>Player {state.results[0].winner} led the first vote.</p></div>}</aside>
        </div>}
        {phase === 'finished' && <section className="card finish"><div className="winner-avatar">{state.winner}</div><div className="eyebrow">YOUR DECISION MAKER</div><h2>Player {state.winner}</h2><p>The final round determines the selected Decision Maker.<br/>Thank you for contributing your perspective.</p><div className="results">{state.results.map(r => <div key={r.round}><h3>Round {r.round}</h3>{state.labels.map(p => <div className="result-row" key={p}><span>Player {p}</span><div className="bar"><div style={{width:`${r.counts[p]/3*100}%`}}/></div><strong>{r.counts[p]}</strong></div>)}<small>{r.abstentions} abstention{r.abstentions === 1 ? '' : 's'}</small></div>)}</div><p className="muted">Ties are resolved in label order: A, then B, then C.</p><button onClick={() => {sessionStorage.removeItem('decision-lab'); setIdentity(null); setState(null); setVote(null)}}>Start a new session</button></section>}
        {!connected && <button className="reset" onClick={() => {sessionStorage.removeItem('decision-lab');setIdentity(null);setState(null)}}>Leave and start a new session</button>}
      </>}
      {error && <p className="error" role="alert">{error}</p>}
    </main><footer><span>Decision Lab</span><span>A lightweight group decision experiment</span></footer>
  </div>
}
createRoot(document.getElementById('root')).render(<App/>);
