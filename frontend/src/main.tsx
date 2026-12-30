import React from 'react'
import ReactDOM from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from './App'
import './style.css'
const client = new QueryClient({defaultOptions:{queries:{refetchInterval:15000,staleTime:5000,
  retry:(failureCount,error)=>failureCount<3&&/(Cannot reach|HTTP 502|HTTP 503|HTTP 504|fetch failed|network)/i.test(String(error)),
  retryDelay:attempt=>Math.min(750*2**attempt,5000)}}})
ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode><QueryClientProvider client={client}><App/></QueryClientProvider></React.StrictMode>)
