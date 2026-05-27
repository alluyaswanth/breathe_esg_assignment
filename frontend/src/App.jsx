import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { useState, useEffect } from 'react'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import ReviewTable from './pages/ReviewTable'
import Upload from './pages/Upload'
import Batches from './pages/Batches'
import Layout from './components/Layout'

function PrivateRoute({ children }) {
  const token = localStorage.getItem('token')
  return token ? children : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/" element={<PrivateRoute><Layout /></PrivateRoute>}>
          <Route index element={<Dashboard />} />
          <Route path="review" element={<ReviewTable />} />
          <Route path="upload" element={<Upload />} />
          <Route path="batches" element={<Batches />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
