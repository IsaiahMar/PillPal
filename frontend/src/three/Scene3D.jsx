import { Component, lazy, Suspense } from 'react'

// 3D is decoration on top of an accessible page: if WebGL is unavailable, render the fallback.
class WebGLBoundary extends Component {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() { return this.state.failed ? this.props.fallback ?? null : this.props.children }
}

export const BlisterScene = lazy(() => import('./BlisterScene'))
export const CapsuleHero = lazy(() => import('./CapsuleHero'))
export const HeroScene = lazy(() => import('./OrganizerScenes').then((m) => ({ default: m.HeroScene })))
export const StoryScene = lazy(() => import('./OrganizerScenes').then((m) => ({ default: m.StoryScene })))

export function Scene3D({ children, fallback = null }) {
  return (
    <WebGLBoundary fallback={fallback}>
      <Suspense fallback={fallback}>{children}</Suspense>
    </WebGLBoundary>
  )
}
