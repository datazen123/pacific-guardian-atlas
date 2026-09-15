-- PostgreSQL + PostGIS schema for Pacific Guardian Atlas
-- Foundation tables: events, organizations, documents

CREATE SCHEMA IF NOT EXISTS pg_atlas;

-- Organizations (government agencies, research institutions)
CREATE TABLE IF NOT EXISTS pg_atlas.organizations (
  id SERIAL PRIMARY KEY,
  name VARCHAR(255) NOT NULL UNIQUE,
  name_ja VARCHAR(255),
  organization_type VARCHAR(50), -- 'government', 'research', 'municipality'
  url TEXT,
  description TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Core earthquake events (canonical timeline from JMA + NIED)
CREATE TABLE IF NOT EXISTS pg_atlas.events (
  id SERIAL PRIMARY KEY,
  event_id VARCHAR(100) UNIQUE NOT NULL,
  event_type VARCHAR(50), -- 'Earthquake', 'Tsunami', 'Volcano'
  origin_time TIMESTAMP NOT NULL,
  latitude DECIMAL(10, 6),
  longitude DECIMAL(10, 6),
  depth_km DECIMAL(8, 2),
  magnitude DECIMAL(4, 2),
  magnitude_type VARCHAR(10), -- 'M', 'Mj', 'Mw'
  max_shindo VARCHAR(10), -- JMA seismic intensity
  tsunami_warning VARCHAR(50), -- 'None', 'Warning', 'Advisory'
  source_organization_id INTEGER REFERENCES pg_atlas.organizations(id),
  source_url TEXT,
  raw_data JSONB,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_events_origin_time ON pg_atlas.events(origin_time DESC);
CREATE INDEX idx_events_location ON pg_atlas.events USING GIST (ST_Point(longitude, latitude));

-- Government documents (policies, committee minutes, disaster reports)
CREATE TABLE IF NOT EXISTS pg_atlas.documents (
  id SERIAL PRIMARY KEY,
  doc_id VARCHAR(255) UNIQUE NOT NULL,
  title VARCHAR(500),
  title_ja VARCHAR(500),
  organization_id INTEGER REFERENCES pg_atlas.organizations(id),
  document_type VARCHAR(50), -- 'policy', 'committee_minutes', 'white_paper', 'press_release'
  published_date DATE,
  url TEXT,
  pdf_url TEXT,
  language VARCHAR(10),
  raw_text TEXT,
  metadata JSONB,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_documents_org_id ON pg_atlas.documents(organization_id);
CREATE INDEX idx_documents_published_date ON pg_atlas.documents(published_date DESC);

-- Extracted evidence claims from documents
CREATE TABLE IF NOT EXISTS pg_atlas.evidence_objects (
  id SERIAL PRIMARY KEY,
  evidence_id VARCHAR(255) UNIQUE NOT NULL,
  document_id INTEGER REFERENCES pg_atlas.documents(id),
  event_id INTEGER REFERENCES pg_atlas.events(id),
  claim_text TEXT NOT NULL,
  evidence_type VARCHAR(50), -- 'gap', 'recommendation', 'finding', 'lesson_learned'
  confidence DECIMAL(3, 2),
  tags JSONB,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_evidence_doc_id ON pg_atlas.evidence_objects(document_id);
CREATE INDEX idx_evidence_event_id ON pg_atlas.evidence_objects(event_id);
