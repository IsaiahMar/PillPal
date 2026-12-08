// @ts-check
import { defineConfig } from 'astro/config'
import react from '@astrojs/react'
import tailwindcss from '@tailwindcss/vite'
import basicSsl from '@vitejs/plugin-basic-ssl'

// `npm run dev:phone` serves the app over https on your Wi-Fi so a phone can open it (phones only
// allow the camera on https pages). API calls go through this server to the backend, so the phone
// only needs to reach one address. The certificate is self-signed: the phone will warn once.
const phone = process.env.PHONE === '1'
const apiTarget = process.env.API_PROXY_TARGET ?? 'http://localhost:8000'

export default defineConfig({
  integrations: [react()],
  server: phone ? { host: true } : {},
  vite: {
    plugins: [tailwindcss(), ...(phone ? [basicSsl()] : [])],
    server: phone ? { proxy: { '/api': { target: apiTarget, changeOrigin: true } } } : {},
  },
  devToolbar: { enabled: false },
})
