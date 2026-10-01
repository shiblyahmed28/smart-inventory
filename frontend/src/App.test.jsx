import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';

function Status({ ok = true, text }) {
  return (
    <span className={`status ${ok ? 'good' : 'bad'}`}>
      {text}
    </span>
  );
}

describe('Status component', () => {
  it('renders text content', () => {
    const { container } = render(<Status text="Active" />);
    expect(container.textContent).toContain('Active');
  });

  it('applies good class when ok', () => {
    const { container } = render(<Status ok={true} text="OK" />);
    expect(container.querySelector('.status').className).toContain('good');
  });

  it('applies bad class when not ok', () => {
    const { container } = render(<Status ok={false} text="Inactive" />);
    expect(container.querySelector('.status').className).toContain('bad');
  });
});
