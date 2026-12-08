import React, { useLayoutEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, ChevronLeft, ChevronRight, Fingerprint, Heart, KeyRound, MessageCircle, ShieldCheck } from 'lucide-react'
import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { ROUTES } from '@/constants/routes'
import './LandingPage.css'

gsap.registerPlugin(ScrollTrigger)

const features = [
  [Fingerprint, 'Recognize the unusual', 'See when a sign-in comes from a new device or an unexpected country.'],
  [KeyRound, 'Check who’s there', 'Ask for a one-time code when a sign-in needs a closer look.'],
  [ShieldCheck, 'Take back control', 'Review alerts, end a session, or block an account from the admin console.'],
]
const steps = [
  ['Sign in', 'An employee enters their credentials.'],
  ['Read the signals', 'Sentinel assesses the device, location, and login activity.'],
  ['Choose a response', 'Allow access, request verification, or block the attempt.'],
]
const stories = [
  ['Employee', 'When a sign-in needs another check, I can confirm it with a code on my phone.'],
  ['Security analyst', 'I can review where an unfamiliar session began before deciding what to do.'],
  ['Administrator', 'Once I’ve reviewed a blocked account, I can restore access from the console.'],
]
function Leaves() {
  return <span className="felt-leaves" aria-hidden="true"><i/><i/><i/></span>
}
function Wave({ connector = false }) {
  return <svg aria-hidden="true" className={connector ? 'step-wave' : 'hero-wave'} viewBox="0 0 900 90" preserveAspectRatio="none"><path pathLength="1" d="M0 64 C150 60 165 5 305 42 S490 90 610 45 S810 0 900 35" /></svg>
}
export default function LandingPage() {
  const root = useRef(null)
  const [story, setStory] = useState(0)
  useLayoutEffect(() => {
    const el = root.current
    const mm = gsap.matchMedia()
    mm.add('(prefers-reduced-motion: no-preference)', () => {
      const q = gsap.utils.selector(el)
      const intro = gsap.timeline({ defaults: { ease: 'power2.out' } })
      intro.from(q('.hero-art'), { opacity: 0, duration: .65 })
        .from(q('h1 span'), { opacity: 0, y: 12, stagger: .09 }, '-=.35')
        .from(q('.hero-copy p, .hero-actions'), { opacity: 0, y: 10, stagger: .12 }, '-=.15')
        .from(q('.phone-float'), { opacity: 0, stagger: .15 }, '<')
      gsap.from(q('.hero-wave path'), { strokeDashoffset: 1, duration: 3 })
      gsap.from(q('.feature-card'), { y: 22, opacity: 0, stagger: .14, scrollTrigger: { trigger: q('.features')[0], start: 'top 85%' } })
      gsap.from(q('.step-wave path'), { strokeDashoffset: 1, ease: 'none', scrollTrigger: { trigger: q('.steps')[0], start: 'top 85%', end: 'bottom 55%', scrub: true } })
      q('.metric strong').forEach(node => {
        gsap.from(node, { textContent: 0, snap: { textContent: 1 }, duration: 1.1, scrollTrigger: { trigger: node, start: 'top 95%' } })
      })
      const hero = q('.studio-hero')[0]
      const floats = q('.phone-signals')[0]
      function move(event) {
        if (event.pointerType !== 'mouse') return
        const box = hero.getBoundingClientRect()
        gsap.to(floats, { x: 8 * ((event.clientX - box.left) / box.width - .5), y: 8 * ((event.clientY - box.top) / box.height - .5), overwrite: true })
      }
      hero.addEventListener('pointermove', move)
      return () => { hero.removeEventListener('pointermove', move); gsap.killTweensOf(floats) }
    }, el)
    return () => mm.revert()
  }, [])
  const signIn = <Link className="felt-button" to={ROUTES.LOGIN}>Get Started <ArrowRight size={16}/></Link>
  return <div className="sentinel-landing" ref={root}>
    <header className="studio-nav"><a href="#home" className="studio-brand"><ShieldCheck/> AI-ATO Sentinel</a><nav aria-label="Main navigation"><a href="#features">Features</a><Link to={ROUTES.LOGIN}>Sign in <ArrowRight size={15}/></Link></nav></header>
    <main id="home">
      <section className="studio-hero">
        <div className="hero-scene"><img className="hero-art" src="/images/sentinel-studio.webp" width="1536" height="1024" alt="A clay figure checks her phone among soft felt leaves." fetchPriority="high"/>
        <div className="phone-signals" aria-hidden="true"><span className="phone-float"><MessageCircle size={16}/></span><span className="phone-float"><Heart size={14}/></span><span className="phone-float"><ShieldCheck size={15}/> Identity check</span></div></div>
        <Wave/><div className="hero-copy"><h1>{['A','safer','place','to','sign','in.'].map(word => <React.Fragment key={word}><span>{word}</span>{' '}</React.Fragment>)}</h1><p>Spot unusual logins and protect your team’s accounts with AI-ATO Sentinel.</p><div className="hero-actions">{signIn}<a className="felt-secondary" href="#features">Learn More</a></div></div>
      </section>
      <section className="studio-section features" id="features"><h2>Protection at every sign-in</h2><div className="studio-grid">{features.map(([Icon,title,body]) => <article className="feature-card" key={title}><Icon/><h3>{title}</h3><p>{body}</p></article>)}</div></section>
      <section className="studio-section steps"><h2>How it works</h2><div className="step-track"><Wave connector/><ol className="studio-grid">{steps.map(([title,body],i) => <li key={title}><b>{i+1}</b><h3>{title}</h3><p>{body}</p></li>)}</ol></div></section>
      <section className="studio-section metrics"><h2>Sentinel in numbers</h2><div className="studio-grid">{[[3,'Risk responses'],[2,'Roles: employee and admin'],[1,'Admin console']].map(([n,label]) => <div className="metric" key={label}><strong>{n}</strong><span>{label}</span></div>)}</div></section>
      <section className="studio-section stories"><h2>Inside the workflow</h2><small>Illustrative testimonials</small><div aria-live="polite"><blockquote>“{stories[story][1]}”</blockquote><b>{stories[story][0]}</b></div><div className="slider-controls"><button aria-label="Previous testimonial" onClick={()=>setStory(i=>(i+2)%3)}><ChevronLeft/></button><span>{story+1} / 3</span><button aria-label="Next testimonial" onClick={()=>setStory(i=>(i+1)%3)}><ChevronRight/></button></div></section>
      <section className="studio-cta"><Leaves/><h2>Secure your next sign-in.</h2>{signIn}<Leaves/></section>
    </main><footer className="studio-footer"><span>AI-ATO Sentinel</span><a href="#home">Back to top ↑</a></footer>
  </div>
}

