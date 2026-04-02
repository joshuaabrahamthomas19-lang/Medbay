import React from 'react';

const SectionCard = ({ title, subtitle, children }) => {
  return (
    <article className="section-card">
      <div className="section-card-header">
        <h3>{title}</h3>
        {subtitle ? <p>{subtitle}</p> : null}
      </div>
      <div>{children}</div>
    </article>
  );
};

export default SectionCard;
