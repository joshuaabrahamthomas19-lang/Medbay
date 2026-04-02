import { render, screen } from '@testing-library/react';
import App from './App';

test('renders hospital operations header', () => {
  render(<App />);
  const header = screen.getByText(/Hospital Operations Command Center/i);
  expect(header).toBeInTheDocument();
});
