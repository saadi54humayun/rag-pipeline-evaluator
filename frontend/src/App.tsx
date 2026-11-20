import './App.css'
import Welcome from './pages/Welcome.tsx'
import Signup from './pages/Signup.tsx'
import Login from './pages/Login.tsx'
import Home from './pages/Home.tsx'
import GenerationEvaluation from './pages/GenerationEvaluation.tsx'
import RetrievalEvaluation from './pages/RetrievalEvaluation.tsx'
import AccountSettings from './pages/AccountSettings.tsx'
import MyReports from './pages/MyReports.tsx'
import SystemLogs from './pages/SystemLogs.tsx'
import UserManagement from './pages/UserManagement.tsx'
import TestEvaluation from './pages/TestEvaluation.tsx'
import AppShell from './components/AppShell.tsx'
// import ABTesting from './pages/ABTesting.tsx'
import { RequestResetPassword, ResetPassword } from './pages/ResetPassword.tsx'
import { BrowserRouter as Router, Routes, Route} from 'react-router-dom';

function App() {
  
  // <Route path = "/ab-testing" element={<ABTesting/>}/>
  return (
    <Router>
      <Routes>
        <Route path = "/" element={<Welcome/>}/>
        <Route path = "/register" element={<Signup/>}/>
        <Route path = "/login" element={<Login/>}/>
        <Route element={<AppShell/>}>
          <Route path = "/home" element={<Home/>}/>
          <Route path = "/generation-evaluation" element={<GenerationEvaluation/>}/>
          <Route path = "/retrieval-evaluation" element={<RetrievalEvaluation/>}/>
          <Route path = "/test-evaluation" element={<TestEvaluation/>}/>
          <Route path = "/my-reports" element={<MyReports/>}/>
          <Route path = "/account-settings" element={<AccountSettings/>}/>
          <Route path = "/system-logs" element={<SystemLogs/>}/>
          <Route path = "/user-management" element={<UserManagement/>}/>
        </Route>
        <Route path = "/request-reset-password" element={<RequestResetPassword/>}/>
        <Route path = "/reset-password" element={<ResetPassword/>}/>


      </Routes>
    </Router>
  );
}

export default App
