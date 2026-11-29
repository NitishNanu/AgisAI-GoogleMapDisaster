import React from "react";

class ErrorBoundary extends React.Component {
    constructor(props) {
        super(props);
        this.state = { hasError: false, error: null };
    }

    static getDerivedStateFromError(error) {
        return { hasError: true, error };
    }

    componentDidCatch(error, errorInfo) {
        console.error("ErrorBoundary caught an unhandled error:", error, errorInfo);
    }

    render() {
        if (this.state.hasError) {
            return (
                <div style={{ padding: "32px", fontFamily: "sans-serif", background: "#0f172a", color: "#f8fafc", minHeight: "100vh" }}>
                    <div style={{ maxWidth: "600px", margin: "40px auto", background: "#1e293b", padding: "24px", borderRadius: "8px", border: "1px solid #ef4444" }}>
                        <h2 style={{ color: "#ef4444", marginTop: 0 }}>Application Encountered an Error</h2>
                        <p style={{ color: "#94a3b8" }}>An unexpected error occurred in the dashboard view.</p>
                        <pre style={{ background: "#0f172a", padding: "12px", borderRadius: "4px", color: "#fca5a5", overflowX: "auto" }}>
                            {this.state.error?.message || "Unknown error"}
                        </pre>
                        <button
                            onClick={() => window.location.reload()}
                            style={{ marginTop: "16px", padding: "8px 16px", background: "#3b82f6", color: "#fff", border: "none", borderRadius: "4px", cursor: "pointer" }}
                        >
                            Reload Dashboard
                        </button>
                    </div>
                </div>
            );
        }
        return this.props.children;
    }
}

export default ErrorBoundary;
