import type { Metadata } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'Boom 1000 | Deriv Demo Console',
  description: 'Local demo console for the BOOM1000 confirmed-breakout multiplier strategy.',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-dark-950 text-white">
        {children}
      </body>
    </html>
  )
}
