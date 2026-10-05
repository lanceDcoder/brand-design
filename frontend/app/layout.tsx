import type { Metadata } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'Deriv Grid Bot - Trading Dashboard',
  description: 'Automated grid trading bot for Deriv contracts',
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
