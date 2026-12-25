
import { motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { getMyProfile } from './lib/api'
import { Canvas, useFrame } from '@react-three/fiber'
import {
  Float,
  Environment,
  MeshTransmissionMaterial,
} from '@react-three/drei'
import * as THREE from 'three'
import {
  AudioWaveform,
  ArrowUpRight,
  Play,
  Sparkles,
  FileAudio,
  Search,
  WandSparkles,
  Clock3,
  ShieldCheck,
  Menu,
  X,
  ChevronRight,
} from 'lucide-react'
import './App.css'
import { onAuthStateChanged, signInWithPopup, signOut } from 'firebase/auth'
import { auth, googleProvider } from './lib/firebase'
import type { User } from 'firebase/auth'

function OrbScene() {
  const rings = useRef<THREE.Group>(null!)

  useFrame((_, delta) => {
    if (rings.current) {
      rings.current.rotation.y += delta * 0.16
      rings.current.rotation.x += delta * 0.07
    }
  })

  return (
    <>
      <ambientLight intensity={0.8} />
      <directionalLight position={[3, 4, 5]} intensity={3} />
      <pointLight position={[-3, 1, 2]} color="#b99aff" intensity={5} />
      <pointLight position={[3, -2, -2]} color="#e4c9ff" intensity={3} />

      <Environment preset="studio" />

      <Float speed={1.5} rotationIntensity={0.18} floatIntensity={0.35}>
        <group>
          <mesh scale={0.64}>
            <sphereGeometry args={[1, 64, 64]} />
            <meshPhysicalMaterial
              color="#a981f5"
              emissive="#8252d8"
              emissiveIntensity={0.45}
              roughness={0.25}
              metalness={0.12}
              transparent
              opacity={0.48}
            />
          </mesh>

          <mesh>
            <sphereGeometry args={[1.12, 96, 96]} />
            <MeshTransmissionMaterial
              color="#d8c5ff"
              transmission={1}
              thickness={1.8}
              roughness={0.07}
              ior={1.28}
              chromaticAberration={0.055}
              anisotropy={0.15}
              distortion={0.12}
              distortionScale={0.12}
              temporalDistortion={0.08}
              samples={8}
              resolution={256}
            />
          </mesh>

          <group ref={rings}>
            <mesh rotation={[Math.PI / 2.3, 0.25, 0]}>
              <torusGeometry args={[1.42, 0.009, 16, 160]} />
              <meshBasicMaterial color="#a88bea" transparent opacity={0.65} />
            </mesh>

            <mesh rotation={[0.9, 0.7, 0.4]}>
              <torusGeometry args={[1.52, 0.006, 16, 160]} />
              <meshBasicMaterial color="#d3b77e" transparent opacity={0.55} />
            </mesh>

            <mesh rotation={[1.5, 1.1, 0.8]}>
              <torusGeometry args={[1.62, 0.004, 16, 160]} />
              <meshBasicMaterial color="#c7b0ff" transparent opacity={0.38} />
            </mesh>

            <mesh position={[1.45, 0.65, 0.2]}>
              <sphereGeometry args={[0.045, 24, 24]} />
              <meshBasicMaterial color="#e7d8ff" />
            </mesh>

            <mesh position={[-1.35, -0.55, 0.3]}>
              <sphereGeometry args={[0.035, 24, 24]} />
              <meshBasicMaterial color="#d3b77e" />
            </mesh>

            <mesh position={[0.25, 1.48, -0.2]}>
              <sphereGeometry args={[0.025, 24, 24]} />
              <meshBasicMaterial color="#ffffff" />
            </mesh>
          </group>
        </group>
      </Float>
    </>
  )
}

function AudioOrb() {
  return (
    <Canvas
      camera={{ position: [0, 0, 4.8], fov: 42 }}
      dpr={[1, 1.5]}
      gl={{ alpha: true, antialias: true }}
    >
      <OrbScene />
    </Canvas>
  )
}

const features = [
  {
    number: '01',
    icon: AudioWaveform,
    title: 'Accurate Transcription',
    description: 'Turn spoken words into clear, searchable text with AI-powered transcription.',
  },
  {
    number: '02',
    icon: Search,
    title: 'Smart Content Search',
    description: 'Find important moments and information across your video transcripts.',
  },
  {
    number: '03',
    icon: Sparkles,
    title: 'AI-Powered Insights',
    description: 'Discover key ideas, summaries, and meaningful takeaways from your videos.',
  },
  {
    number: '04',
    icon: Clock3,
    title: 'Save Time',
    description: 'Quickly understand lengthy videos without watching every minute.',
  },
  {
    number: '05',
    icon: ShieldCheck,
    title: 'Secure Processing',
    description: 'Keep your content protected while transforming it into useful knowledge.',
  },
  {
    number: '06',
    icon: FileAudio,
    title: 'Organized Content',
    description: 'Make your audio and video content easier to manage and revisit.',
  },
]


function App() {
  const [menuOpen, setMenuOpen] = useState(false)
  const [user, setUser] = useState<User | null>(null)
  const [authLoading, setAuthLoading] = useState(true)
  const [authError, setAuthError] = useState('')
  const [backendProfile, setBackendProfile] = useState<{
    id: number
    firebase_uid: string
    email: string
    created_at: string
  } | null>(null)
  const [backendError, setBackendError] = useState('')

  useEffect(() => {
    let active = true
    let requestId = 0

    const unsubscribe = onAuthStateChanged(auth, async (currentUser) => {
      const currentRequest = ++requestId

      setUser(currentUser)
      setBackendError('')

      if (!currentUser) {
        setBackendProfile(null)
        setAuthLoading(false)
        return
      }

      setAuthLoading(true)

      try {
        const idToken = await currentUser.getIdToken()
        const profile = await getMyProfile(idToken)

        if (active && currentRequest === requestId) {
          setBackendProfile(profile)
        }
      } catch (error) {
        console.error('Backend profile request failed:', error)

        if (active && currentRequest === requestId) {
          setBackendProfile(null)
          setBackendError(
            'Unable to connect to the VoxScribe backend. Please try again.',
          )
        }
      } finally {
        if (active && currentRequest === requestId) {
          setAuthLoading(false)
        }
      }
    })

    return () => {
      active = false
      requestId++
      unsubscribe()
    }
  }, [])

  const handleGoogleSignIn = async () => {
    setAuthError('')
    setBackendError('')

    try {
      await signInWithPopup(auth, googleProvider)
    } catch (error) {
      console.error('Google sign-in failed:', error)
      setAuthError('Unable to sign in with Google. Please try again.')
    }
  }

  const handleSignOut = async () => {
    setAuthError('')

    try {
      await signOut(auth)
    } catch (error) {
      console.error('Sign-out failed:', error)
      setAuthError('Unable to sign out. Please try again.')
    }
  }

  const scrollTo = (id: string) => {
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' })
    setMenuOpen(false)
  }

  return (
    <main className="site-shell">
      <div className="announcement">
        <Sparkles size={14} />
        <span>Meet a smarter way to understand your videos</span>
        <ChevronRight size={14} />
      </div>

      <header className="navbar">
        <a className="brand" href="#home" aria-label="VoxScribe home">
          <span className="brand-icon">
            <AudioWaveform size={23} />
          </span>
          <span>VoxScribe<span className="brand-ai">.AI</span></span>
        </a>

        <nav className={menuOpen ? 'nav-links open' : 'nav-links'}>
          <button onClick={() => scrollTo('features')}>Features</button>
          <button onClick={() => scrollTo('how-it-works')}>How it works</button>
          <button onClick={() => scrollTo('about')}>About</button>
        </nav>

        <div className="nav-actions">
          {authLoading ? null : user ? (
            <>
              <span className="user-greeting">
                Hi, {backendProfile?.email || user.displayName || user.email}
              </span>
              <button className="signin-button" onClick={handleSignOut}>
                Sign out
              </button>
            </>
          ) : (
            <>
              <button className="signin-button" onClick={handleGoogleSignIn}>
                Sign in
              </button>
              <button className="primary-button nav-cta" onClick={handleGoogleSignIn}>
                Get started <ArrowUpRight size={16} />
              </button>
            </>
          )}
        </div>

        <button
          className="mobile-menu"
          aria-label="Toggle navigation"
          onClick={() => setMenuOpen(!menuOpen)}
        >
          {menuOpen ? <X /> : <Menu />}
        </button>
      </header>

      {authError && (
        <p className="auth-error" role="alert">
          {authError}
        </p>
      )}

      {backendError && (
        <p className="auth-error" role="alert">
          {backendError}
        </p>
      )}

      <section className="hero-section" id="home">
        <div className="hero-copy">
          <motion.div
            className="eyebrow"
            initial={{ opacity: 0, y: 15 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6 }}
          >
            <span className="eyebrow-dot" />
            YOUR VIDEOS, UNDERSTOOD
          </motion.div>

          <motion.h1
            initial={{ opacity: 0, y: 25 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7, delay: 0.1 }}
          >
            Every video has
            <br />
            a story. <span>Make it</span>
            <br />
            <span className="gradient-text">searchable.</span>
          </motion.h1>

          <motion.p
            className="hero-description"
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7, delay: 0.2 }}
          >
            Transform videos into accurate transcripts, meaningful summaries
            and actionable insights — all in one intelligent workspace.
          </motion.p>

          <motion.div
            className="hero-buttons"
            initial={{ opacity: 0, y: 15 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7, delay: 0.3 }}
          >
            <button className="primary-button hero-cta" onClick={() => scrollTo('get-started')}>
              Get started <ArrowUpRight size={18} />
            </button>
            <button className="secondary-button" onClick={() => scrollTo('how-it-works')}>
              <Play size={16} fill="currentColor" /> See how it works
            </button>
          </motion.div>

          <motion.div
            className="trust-note"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.7 }}
          >
            <ShieldCheck size={17} />
            <span>Designed for your ideas, powered by AI</span>
          </motion.div>
        </div>

        <motion.div
          className="orb-stage"
          initial={{ opacity: 0, scale: 0.8 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 1, delay: 0.2 }}
        >
          <div className="orb-glow" />
          <div className="orb-ring ring-one" />
          <div className="orb-ring ring-two" />

          <div className="orb-canvas">
            <AudioOrb />
          </div>

          <div className="floating-card card-transcript">
            <span className="mini-icon"><AudioWaveform size={17} /></span>
            <div>
              <strong>Transcription ready</strong>
              <small>Your words, beautifully organized</small>
            </div>
            <span className="status-dot" />
          </div>

          <div className="floating-card card-ai">
            <span className="mini-icon sparkle-icon"><Sparkles size={17} /></span>
            <div>
              <strong>AI insights</strong>
              <small>Finding the important moments</small>
            </div>
          </div>

          <div className="orb-caption">INTELLIGENCE IN EVERY SECOND</div>
        </motion.div>
      </section>

      <section className="feature-section" id="features">
        <div className="section-heading">
          <span className="eyebrow">ONE WORKSPACE. MORE POSSIBILITIES.</span>
          <h2>From watching to <span>understanding.</span></h2>
          <p>Everything you need to make your video content more useful.</p>
        </div>

        <div className="feature-grid">
          {features.map((feature, index) => {
            const Icon = feature.icon

            return (
              <motion.article
                className="feature-card"
                key={feature.number}
                initial={{ opacity: 0, y: 25 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ delay: index * 0.12, duration: 0.5 }}
              >
                <div className="feature-top">
                  <span className="feature-icon"><Icon size={23} /></span>
                  <span className="feature-number">{feature.number}</span>
                </div>
                <h3>{feature.title}</h3>
                <p>{feature.description}</p>
                <span className="feature-arrow"><ArrowUpRight size={19} /></span>
              </motion.article>
            )
          })}
        </div>
      </section>

      <section className="process-section" id="how-it-works">
        <div className="process-copy">
          <span className="eyebrow">SIMPLE BY DESIGN</span>
          <h2>Your content.<br /><span>Three simple steps.</span></h2>
          <p>Go from raw video to organized knowledge with a straightforward workflow.</p>
        </div>

        <div className="process-steps">
          <div className="process-step">
            <span className="step-icon"><FileAudio /></span>
            <div><small>STEP 01</small><h3>Upload your video</h3><p>Choose the video you want to understand.</p></div>
          </div>
          <div className="process-step">
            <span className="step-icon"><WandSparkles /></span>
            <div><small>STEP 02</small><h3>Let AI do its work</h3><p>Our processing pipeline transcribes your content.</p></div>
          </div>
          <div className="process-step">
            <span className="step-icon"><Clock3 /></span>
            <div><small>STEP 03</small><h3>Explore your insights</h3><p>Search, read and work with your transcript.</p></div>
          </div>
        </div>
      </section>

      <section className="closing-section" id="get-started">
        <div className="closing-orb" />
        <span className="eyebrow">YOUR NEXT IDEA STARTS HERE</span>
        <h2>Make every minute<br />of video <span>matter.</span></h2>
        <p>Your intelligent video workspace is waiting.</p>
        <button
          className="primary-button hero-cta"
          onClick={user ? () => scrollTo('home') : handleGoogleSignIn}
        >
          {user ? 'Explore VoxScribe' : 'Get started with Google'}
          <ArrowUpRight size={18} />
        </button>
      </section>

      <footer className="footer" id="about">
        <a className="brand" href="#home">
          <span className="brand-icon"><AudioWaveform size={21} /></span>
          <span>VoxScribe<span className="brand-ai">.AI</span></span>
        </a>
        <span>Turn video into knowledge.</span>
        <span>© 2026 VoxScribe-AI</span>
      </footer>
    </main>
  )
}

export default App
