import React, { useLayoutEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, Check, Fingerprint, KeyRound, ShieldOff } from 'lucide-react'
import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { ROUTES } from '@/constants/routes'
import './LandingPage.css'

gsap.registerPlugin(ScrollTrigger)

const examples = [
  { name: 'Familiar device', icon: Fingerprint, result: 'Access approved', detail: 'The employee signs in from a recognized device and location.' },
  { name: 'New location', icon: KeyRound, result: 'Verification needed', detail: 'An unfamiliar location prompts an extra identity check.' },
  { name: 'Repeated failures', icon: ShieldOff, result: 'Account blocked', detail: 'Repeated failed attempts lock the account for an administrator to review.' },
]

export default function LandingPage() {
  const root = useRef(null)
  const [selected, select] = useState(0)
  const example = examples[selected]

  useLayoutEffect(() => {
    const motion = gsap.matchMedia()
    motion.add('(prefers-reduced-motion: no-preference)', () => {
      const q = gsap.utils.selector(root.current)
      gsap.from(q('.tl-title span, .tl-intro, .tl-actions'), { y: 18, opacity: 0, stagger: .11, duration: .75, ease: 'power3.out' })
      gsap.from(q('.tl-demo'), { y: 22, duration: .8, scrollTrigger: { trigger: q('.tl-demo')[0], start: 'top 95%' } })
    }, root)
    return () => motion.revert()
  }, [])

  return <div className="tl" ref={root}>
    <header className="tl-nav"><a className="tl-brand" href="#top"><img src="/trustleaf.svg" alt=""/>TrustLeaf</a><Link to={ROUTES.LOGIN}>Sign in <ArrowUpRight size={16}/></Link></header>
    <main id="top">
      <section className="tl-hero" aria-labelledby="tl-title">
        <div className="tl-scene">
          <img className="tl-art" src="/images/sentinel-studio.webp" width="1536" height="1024" alt="A felt figure in a sage coat checking her phone." fetchPriority="high"/>
          <div className="tl-signal" aria-hidden="true"><i/><span><Check size={15}/> Identity verified</span></div>
        </div>
        <div className="tl-copy">
          <h1 className="tl-title" id="tl-title"><span>Sign in with</span>{' '}<span>peace of mind.</span></h1>
          <p className="tl-intro">TrustLeaf spots unusual sign-ins and helps your team protect the accounts behind them.</p>
          <div className="tl-actions"><Link to={ROUTES.LOGIN}>Get started <ArrowUpRight size={18}/></Link><a href="#demo">Try a sign-in</a></div>
        </div>
      </section>
      <section className="tl-demo" id="demo" aria-labelledby="demo-title">
        <div><h2 id="demo-title">What happens at sign-in?</h2><p>Choose an example to see how TrustLeaf responds.</p>
        <div className="tl-options" role="group" aria-label="Example sign-in">{examples.map(({name}, i) => <button type="button" key={name} aria-pressed={selected === i} onClick={() => select(i)}>{name}</button>)}</div></div>
        <div className="tl-result" aria-live="polite"><div key={selected} className="tl-reading"><example.icon aria-hidden="true"/><h3>{example.result}</h3><p>{example.detail}</p></div></div>
      </section>
    </main>
    <footer><span>TrustLeaf</span><a href="#top">Back to top ↑</a></footer>
  </div>
}

