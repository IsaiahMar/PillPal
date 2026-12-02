import { Environment, Lightformer } from '@react-three/drei'

/** Soft "pharmacy counter" lighting built locally (no HDR download). */
export function Studio() {
  return (
    <>
      <ambientLight intensity={0.55} />
      <directionalLight
        position={[3, 7, 4]}
        intensity={1.5}
        castShadow
        shadow-mapSize={[1024, 1024]}
        shadow-bias={-0.0004}
      />
      <Environment resolution={256}>
        <Lightformer form="rect" intensity={3} position={[0, 6, -3]} scale={[12, 3, 1]} />
        <Lightformer form="rect" intensity={1.6} position={[-6, 2, 1]} rotation-y={Math.PI / 2} scale={[8, 2, 1]} />
        <Lightformer form="rect" intensity={1.2} position={[6, 2, 1]} rotation-y={-Math.PI / 2} scale={[8, 2, 1]}  />
        <Lightformer form="ring" intensity={2.4} position={[3, 4, 5]} scale={2.5}  />
      </Environment>
    </>
  )
}
