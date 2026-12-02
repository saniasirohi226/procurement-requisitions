import React from 'react';
import { Link } from 'react-router-dom';

export function RequisitionsTable({ items }) {
  return (
    <div className="table-card">
      <table className="req-table">
        <thead>
          <tr>
            <th>Title</th>
            <th>Vendor</th>
            <th>Department</th>
            <th>Status</th>
            <th className="num-col">Total</th>
            <th>Needed by</th>
            <th>Owner</th>
          </tr>
        </thead>
        <tbody>
          {items.map((req) => (
            <tr key={req.id} className={req.archived_at ? 'row-archived' : ''}>
              <td>
                <Link to={`/requisitions/${req.id}`} className="req-row-link">
                  {req.title}
                </Link>
                {req.archived_at && (
                  <span className="archived-pill">Archived</span>
                )}
              </td>
              <td>{req.vendor_name}</td>
              <td>{req.department}</td>
              <td>
                <div className="status-cell">
                  <span className={`status-badge status-${req.status}`}>
                    {req.status}
                  </span>
                  {req.is_overdue && (
                    <span className="overdue-pill">Overdue</span>
                  )}
                </div>
              </td>
              <td className="num-col money-cell">${req.total}</td>
              <td>{req.needed_by}</td>
              <td>{req.owner_email}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
