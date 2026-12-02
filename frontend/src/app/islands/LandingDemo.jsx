import { BlisterScene, Scene3D } from '../../three/Scene3D'

// A made-up day, used only to demo the blister pack on the front page.
const SAMPLE_DAY = [
  { id: 1, medication_id: 1, status: 'taken', local_time: '8:00 AM' },
  { id: 2, medication_id: 2, status: 'taken', local_time: '9:00 AM' },
  { id: 3, medication_id: 3, status: 'due', local_time: '1:00 PM' },
  { id: 4, medication_id: 4, status: 'upcoming', local_time: '9:00 PM' },
]

export default function LandingDemo() {
  return (
    <Scene3D>
      <BlisterScene doses={SAMPLE_DAY} />
    </Scene3D>
  )
}
