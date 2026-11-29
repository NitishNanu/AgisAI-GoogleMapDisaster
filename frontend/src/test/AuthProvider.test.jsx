import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { AuthProvider, useAuth } from '../context/AuthContext';

function TestConsumer() {
    const { role, isAuthenticated } = useAuth();
    return <div data-testid="consumer">{role} - {String(isAuthenticated)}</div>;
}

describe('AuthProvider Component', () => {
    it('renders children without throwing and provides default auth state', () => {
        render(
            <AuthProvider>
                <TestConsumer />
            </AuthProvider>
        );

        expect(screen.getByTestId('consumer')).toBeInTheDocument();
        expect(screen.getByText(/GUEST - false/i)).toBeInTheDocument();
    });
});
