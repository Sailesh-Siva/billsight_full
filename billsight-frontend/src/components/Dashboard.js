import React, { useState, useEffect } from "react";
import "./Dashboard.css";

function Dashboard() {
  const [file, setFile] = useState(null);
  const [message, setMessage] = useState("");
  const [invoices, setInvoices] = useState([]);
  const [editingId, setEditingId] = useState(null);
  const [newInvoice, setNewInvoice] = useState({ vendor: "", amount: "", invoice_date: "" });

  // Upload tracking
  const [waitingForUpload, setWaitingForUpload] = useState(false);
  const [pendingFilename, setPendingFilename] = useState(null);
  const [preUploadMaxId, setPreUploadMaxId] = useState(0);

  // --- Helper: get max id from list
  const getMaxId = (rows) => (rows && rows.length ? Math.max(...rows.map(r => r.id || 0)) : 0);

  // === Poll invoices every 5s and flip message when a new row appears (ID increased) ===
  useEffect(() => {
    const fetchAndCheck = async () => {
      try {
        const res = await fetch("http://localhost:8000/invoices");
        const data = await res.json();
        const sorted = data.sort((a, b) => b.id - a.id);
        setInvoices(sorted);

        // If we are waiting for the pipeline to insert, detect it by ID bump
        if (waitingForUpload) {
          const newMax = getMaxId(sorted);
          if (newMax > preUploadMaxId) {
            setMessage(`✅ Uploaded: ${pendingFilename}`);
            setWaitingForUpload(false);
            setPendingFilename(null);
          }
        }
      } catch (err) {
        console.error("Failed to fetch invoices:", err);
      }
    };

    fetchAndCheck();
    const interval = setInterval(fetchAndCheck, 5000);
    return () => clearInterval(interval);
  }, [waitingForUpload, preUploadMaxId, pendingFilename]);

  const handleFileChange = (e) => setFile(e.target.files[0]);

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!file) return setMessage("Please select a file to upload.");

    // snapshot current max id and start waiting
    setMessage("⏳ Processing upload, please wait...");
    setPendingFilename(file.name);
    setPreUploadMaxId(getMaxId(invoices));
    setWaitingForUpload(true);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetch("http://localhost:8000/upload", { method: "POST", body: formData });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setMessage(`❌ Error: ${data.detail || "Upload failed"}`);
        setWaitingForUpload(false);
        setPendingFilename(null);
      }
    } catch {
      setMessage("❌ Failed to upload. Check if backend is running.");
      setWaitingForUpload(false);
      setPendingFilename(null);
    } finally {
      setFile(null);
    }
  };

  const handleDelete = async (id) => {
    await fetch(`http://localhost:8000/invoices/${id}`, { method: "DELETE" });
  };

  const handleClear = async () => {
    await fetch("http://localhost:8000/invoices", { method: "DELETE" });
  };

  const handleSaveEdit = async (id) => {
    await fetch(`http://localhost:8000/invoices/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(newInvoice),
    });
    setEditingId(null);
    setNewInvoice({ vendor: "", amount: "", invoice_date: "" });
  };

  const handleAddInvoice = async () => {
    if (!newInvoice.vendor || !newInvoice.amount || !newInvoice.invoice_date) {
      setMessage("Please fill all fields before adding.");
      return;
    }
    await fetch("http://localhost:8000/invoices", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(newInvoice),
    });
    setNewInvoice({ vendor: "", amount: "", invoice_date: "" });
  };

  return (
    <div className="dashboard-container">
      <div className="left-panel">
        <h2>📤 Upload Invoice</h2>
        <form onSubmit={handleUpload}>
          <input type="file" accept="image/*" onChange={handleFileChange} disabled={waitingForUpload} />
          <button type="submit" disabled={waitingForUpload}>Upload</button>
        </form>
        {message && <p>{message}</p>}

        <h3>Add Invoice Manually</h3>
        <input
          placeholder="Vendor"
          value={newInvoice.vendor}
          onChange={(e) => setNewInvoice({ ...newInvoice, vendor: e.target.value })}
        />
        <input
          placeholder="Amount"
          value={newInvoice.amount}
          onChange={(e) => setNewInvoice({ ...newInvoice, amount: e.target.value })}
        />
        <input
          placeholder="YYYY-MM-DD"
          value={newInvoice.invoice_date}
          onChange={(e) => setNewInvoice({ ...newInvoice, invoice_date: e.target.value })}
        />
        <button onClick={handleAddInvoice}>Add</button>
      </div>

      <div className="right-panel">
        <h2>📜 Invoice History</h2>
        <button onClick={handleClear} className="clear-btn">Clear History</button>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Vendor</th>
              <th>Amount</th>
              <th>Date</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {invoices.map((inv) => (
              <tr key={inv.id}>
                <td>{inv.id}</td>
                <td>
                  {editingId === inv.id ? (
                    <input
                      value={newInvoice.vendor}
                      onChange={(e) => setNewInvoice({ ...newInvoice, vendor: e.target.value })}
                    />
                  ) : (
                    inv.vendor
                  )}
                </td>
                <td>
                  {editingId === inv.id ? (
                    <input
                      value={newInvoice.amount}
                      onChange={(e) => setNewInvoice({ ...newInvoice, amount: e.target.value })}
                    />
                  ) : (
                    inv.amount
                  )}
                </td>
                <td>
                  {editingId === inv.id ? (
                    <input
                      value={newInvoice.invoice_date}
                      onChange={(e) => setNewInvoice({ ...newInvoice, invoice_date: e.target.value })}
                    />
                  ) : (
                    inv.invoice_date
                  )}
                </td>
                <td>
                  {editingId === inv.id ? (
                    <button onClick={() => handleSaveEdit(inv.id)}>Save</button>
                  ) : (
                    <>
                      <button
                        onClick={() => {
                          setEditingId(inv.id);
                          setNewInvoice(inv);
                        }}
                      >
                        Edit
                      </button>
                      <button onClick={() => handleDelete(inv.id)}>Delete</button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default Dashboard;
