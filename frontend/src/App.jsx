import React from "react";
import { AuthProvider } from "./context/AuthContext";
import Dashboard from "./pages/Dashboard";
import ErrorBoundary from "./components/common/ErrorBoundary";

function App() {
    return (
        <AuthProvider>
            <ErrorBoundary>
                <Dashboard />
            </ErrorBoundary>
        </AuthProvider>
    );
}

export default App;