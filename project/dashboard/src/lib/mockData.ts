export interface Business {
  id: string; business_name: string; registration_number: string;
  registration_date: string; status: string; entity_type: string;
  naics_code: string; industry: string; city: string; state: string;
  phone?: string; email?: string; website?: string;
  employee_count_range?: string;
}

export interface ApiKey {
  id: string; name: string; prefix: string; created_at: string;
  last_used_at?: string; is_active: boolean;
}

export interface UsageDay {
  date: string; calls: number;
}

export interface SubscriptionPlan {
  id: string; name: string; price: number; monthly_api_limit: number;
  rate_limit_per_minute: number; features: string[];
}

export const mockBusinesses: Business[] = [
  { id: '1', business_name: 'Summit Logistics LLC', registration_number: 'SL-2026-001', registration_date: '2026-06-01', status: 'active', entity_type: 'LLC', naics_code: '493110', industry: 'Transportation', city: 'Austin', state: 'TX', phone: '(512) 555-0101', email: 'info@summitlogistics.com', website: 'summitlogistics.com', employee_count_range: '10-50' },
  { id: '2', business_name: 'BrightWave Technologies Inc.', registration_number: 'BT-2026-002', registration_date: '2026-06-02', status: 'active', entity_type: 'Corporation', naics_code: '541512', industry: 'Technology', city: 'San Francisco', state: 'CA', phone: '(415) 555-0102', email: 'hello@brightwavetech.io', website: 'brightwavetech.io', employee_count_range: '50-200' },
  { id: '3', business_name: 'GreenLeaf Organics', registration_number: 'GL-2026-003', registration_date: '2026-06-03', status: 'active', entity_type: 'LLC', naics_code: '445299', industry: 'Retail', city: 'Portland', state: 'OR', phone: '(503) 555-0103', employee_count_range: '1-10' },
  { id: '4', business_name: 'Atlas Construction Group', registration_number: 'AC-2026-004', registration_date: '2026-06-04', status: 'active', entity_type: 'Corporation', naics_code: '236220', industry: 'Construction', city: 'Phoenix', state: 'AZ', phone: '(602) 555-0104', email: 'bids@atlasconstruction.com', website: 'atlasconstruction.com', employee_count_range: '200-500' },
  { id: '5', business_name: 'Nova Health Solutions', registration_number: 'NH-2026-005', registration_date: '2026-06-05', status: 'active', entity_type: 'LLC', naics_code: '621111', industry: 'Healthcare', city: 'Miami', state: 'FL', phone: '(305) 555-0105', employee_count_range: '50-200' },
  { id: '6', business_name: 'Pioneer Financial Advisors', registration_number: 'PF-2026-006', registration_date: '2026-06-05', status: 'active', entity_type: 'Partnership', naics_code: '523930', industry: 'Finance', city: 'New York', state: 'NY', email: 'advisors@pioneerfin.com', employee_count_range: '10-50' },
  { id: '7', business_name: 'Stellar Education Services', registration_number: 'SE-2026-007', registration_date: '2026-06-06', status: 'active', entity_type: 'LLC', naics_code: '611691', industry: 'Education', city: 'Chicago', state: 'IL', employee_count_range: '10-50' },
  { id: '8', business_name: 'IronWorks Manufacturing Co.', registration_number: 'IW-2026-008', registration_date: '2026-06-06', status: 'active', entity_type: 'Corporation', naics_code: '331110', industry: 'Manufacturing', city: 'Detroit', state: 'MI', phone: '(313) 555-0108', employee_count_range: '500+' },
  { id: '9', business_name: 'BlueSky Real Estate', registration_number: 'BR-2026-009', registration_date: '2026-06-07', status: 'active', entity_type: 'LLC', naics_code: '531210', industry: 'Real Estate', city: 'Denver', state: 'CO', phone: '(720) 555-0109', website: 'blueskyre.com', employee_count_range: '10-50' },
  { id: '10', business_name: 'Quantum Software Labs', registration_number: 'QS-2026-010', registration_date: '2026-06-07', status: 'active', entity_type: 'Corporation', naics_code: '541511', industry: 'Technology', city: 'Seattle', state: 'WA', phone: '(206) 555-0110', email: 'dev@quantumswlabs.com', website: 'quantumswlabs.com', employee_count_range: '50-200' },
  { id: '11', business_name: 'Harvest Table Restaurants', registration_number: 'HT-2026-011', registration_date: '2026-06-01', status: 'active', entity_type: 'LLC', naics_code: '722511', industry: 'Hospitality', city: 'Nashville', state: 'TN', phone: '(615) 555-0111', employee_count_range: '50-200' },
  { id: '12', business_name: 'Evergreen Energy Solutions', registration_number: 'EE-2026-012', registration_date: '2026-05-28', status: 'active', entity_type: 'Corporation', naics_code: '221114', industry: 'Utilities', city: 'San Diego', state: 'CA', phone: '(858) 555-0112', website: 'evergreenenergy.co', employee_count_range: '200-500' },
  { id: '13', business_name: 'Metro Courier Express', registration_number: 'MC-2026-013', registration_date: '2026-05-29', status: 'active', entity_type: 'LLC', naics_code: '492110', industry: 'Transportation', city: 'Houston', state: 'TX', employee_count_range: '10-50' },
  { id: '14', business_name: 'Creative Pulse Agency', registration_number: 'CP-2026-014', registration_date: '2026-05-30', status: 'active', entity_type: 'Partnership', naics_code: '541810', industry: 'Arts', city: 'Los Angeles', state: 'CA', phone: '(310) 555-0114', email: 'hello@creativepulse.agency', employee_count_range: '1-10' },
  { id: '15', business_name: 'Riverside Agricultural Co.', registration_number: 'RA-2026-015', registration_date: '2026-05-25', status: 'active', entity_type: 'Corporation', naics_code: '111219', industry: 'Agriculture', city: 'Fresno', state: 'CA', employee_count_range: '50-200' },
  { id: '16', business_name: 'Peak Fitness Studios', registration_number: 'PF-2026-016', registration_date: '2026-06-02', status: 'active', entity_type: 'LLC', naics_code: '713940', industry: 'Healthcare', city: 'Austin', state: 'TX', phone: '(512) 555-0116', employee_count_range: '1-10' },
  { id: '17', business_name: 'DataVault Security Inc.', registration_number: 'DV-2026-017', registration_date: '2026-06-03', status: 'active', entity_type: 'Corporation', naics_code: '541519', industry: 'Technology', city: 'Boston', state: 'MA', phone: '(617) 555-0117', email: 'security@datavault.io', website: 'datavault.io', employee_count_range: '50-200' },
  { id: '18', business_name: 'Sunrise Bakery & Cafe', registration_number: 'SB-2026-018', registration_date: '2026-06-04', status: 'active', entity_type: 'Sole Proprietorship', naics_code: '311811', industry: 'Retail', city: 'Charleston', state: 'SC', employee_count_range: '1-10' },
  { id: '19', business_name: 'Titan Industrial Supply', registration_number: 'TI-2026-019', registration_date: '2026-05-20', status: 'active', entity_type: 'Corporation', naics_code: '423830', industry: 'Wholesale', city: 'Dallas', state: 'TX', phone: '(214) 555-0119', employee_count_range: '200-500' },
  { id: '20', business_name: 'Horizon Consulting Group', registration_number: 'HC-2026-020', registration_date: '2026-06-01', status: 'active', entity_type: 'Partnership', naics_code: '541611', industry: 'Professional Services', city: 'Atlanta', state: 'GA', email: 'contact@horizongroup.com', website: 'horizongroup.com', employee_count_range: '10-50' },
  { id: '21', business_name: 'Crimson Biotech LLC', registration_number: 'CB-2026-021', registration_date: '2026-05-15', status: 'active', entity_type: 'LLC', naics_code: '325413', industry: 'Manufacturing', city: 'Raleigh', state: 'NC', phone: '(919) 555-0120', employee_count_range: '50-200' },
  { id: '22', business_name: 'Urban Transport Network', registration_number: 'UT-2026-022', registration_date: '2026-06-06', status: 'active', entity_type: 'Corporation', naics_code: '485111', industry: 'Transportation', city: 'New York', state: 'NY', employee_count_range: '500+' },
  { id: '23', business_name: 'Serenity Wellness Spa', registration_number: 'SW-2026-023', registration_date: '2026-05-18', status: 'active', entity_type: 'LLC', naics_code: '812199', industry: 'Healthcare', city: 'Scottsdale', state: 'AZ', phone: '(480) 555-0121', employee_count_range: '1-10' },
  { id: '24', business_name: 'Clearwater Marine Services', registration_number: 'CW-2026-024', registration_date: '2026-06-07', status: 'active', entity_type: 'Corporation', naics_code: '336611', industry: 'Manufacturing', city: 'Tampa', state: 'FL', phone: '(813) 555-0122', employee_count_range: '200-500' },
  { id: '25', business_name: 'Alpine Landscaping Co.', registration_number: 'AL-2026-025', registration_date: '2026-05-22', status: 'active', entity_type: 'LLC', naics_code: '561730', industry: 'Construction', city: 'Minneapolis', state: 'MN', employee_count_range: '10-50' },
  { id: '26', business_name: 'NextGen AI Ventures', registration_number: 'NA-2026-026', registration_date: '2026-06-08', status: 'active', entity_type: 'Corporation', naics_code: '541512', industry: 'Technology', city: 'Palo Alto', state: 'CA', phone: '(650) 555-0123', email: 'founders@nextgenai.vc', website: 'nextgenai.vc', employee_count_range: '10-50' },
  { id: '27', business_name: 'Heritage Trust Bank', registration_number: 'HT-2026-027', registration_date: '2026-05-10', status: 'active', entity_type: 'Corporation', naics_code: '522110', industry: 'Finance', city: 'Charlotte', state: 'NC', phone: '(704) 555-0124', website: 'heritagetrust.bank', employee_count_range: '500+' },
  { id: '28', business_name: 'Rapid Response Plumbing', registration_number: 'RR-2026-028', registration_date: '2026-06-08', status: 'active', entity_type: 'LLC', naics_code: '238220', industry: 'Construction', city: 'Las Vegas', state: 'NV', phone: '(702) 555-0125', employee_count_range: '10-50' },
  { id: '29', business_name: 'CloudNine Software', registration_number: 'CN-2026-029', registration_date: '2026-06-05', status: 'active', entity_type: 'Corporation', naics_code: '511210', industry: 'Technology', city: 'Denver', state: 'CO', phone: '(303) 555-0126', email: 'sales@cloudnine.io', website: 'cloudnine.io', employee_count_range: '50-200' },
  { id: '30', business_name: 'Golden Harvest Farms', registration_number: 'GH-2026-030', registration_date: '2026-04-28', status: 'active', entity_type: 'Partnership', naics_code: '111211', industry: 'Agriculture', city: 'Des Moines', state: 'IA', employee_count_range: '50-200' },
  { id: '31', business_name: 'Silverline Dental Care', registration_number: 'SD-2026-031', registration_date: '2026-06-03', status: 'active', entity_type: 'LLC', naics_code: '621210', industry: 'Healthcare', city: 'Miami', state: 'FL', phone: '(305) 555-0127', employee_count_range: '10-50' },
  { id: '32', business_name: 'Velocity Auto Parts', registration_number: 'VA-2026-032', registration_date: '2026-05-12', status: 'active', entity_type: 'Corporation', naics_code: '441310', industry: 'Retail', city: 'Indianapolis', state: 'IN', phone: '(317) 555-0128', employee_count_range: '200-500' },
  { id: '33', business_name: 'Prism Legal Services', registration_number: 'PL-2026-033', registration_date: '2026-06-01', status: 'active', entity_type: 'Partnership', naics_code: '541110', industry: 'Professional Services', city: 'Washington', state: 'DC', email: 'intake@prismlegal.com', website: 'prismlegal.com', employee_count_range: '10-50' },
  { id: '34', business_name: 'Torchlight Media Group', registration_number: 'TM-2026-034', registration_date: '2026-05-05', status: 'active', entity_type: 'LLC', naics_code: '515120', industry: 'Arts', city: 'Brooklyn', state: 'NY', phone: '(718) 555-0129', employee_count_range: '1-10' },
  { id: '35', business_name: 'Summit Academy', registration_number: 'SA-2026-035', registration_date: '2026-04-15', status: 'active', entity_type: 'Corporation', naics_code: '611110', industry: 'Education', city: 'Salt Lake City', state: 'UT', phone: '(801) 555-0130', website: 'summitacademy.edu', employee_count_range: '50-200' },
  { id: '36', business_name: 'Blackstone Security LLC', registration_number: 'BS-2026-036', registration_date: '2026-06-07', status: 'active', entity_type: 'LLC', naics_code: '561612', industry: 'Professional Services', city: 'Houston', state: 'TX', phone: '(713) 555-0131', email: 'ops@blackstonesec.com', employee_count_range: '200-500' },
  { id: '37', business_name: 'Pacific Breeze Hotels', registration_number: 'PB-2026-037', registration_date: '2026-03-20', status: 'active', entity_type: 'Corporation', naics_code: '721110', industry: 'Hospitality', city: 'Honolulu', state: 'HI', phone: '(808) 555-0132', website: 'pacificbreezehotels.com', employee_count_range: '500+' },
  { id: '38', business_name: 'IronClad Cybersecurity', registration_number: 'IC-2026-038', registration_date: '2026-06-02', status: 'active', entity_type: 'Corporation', naics_code: '541519', industry: 'Technology', city: 'Arlington', state: 'VA', phone: '(703) 555-0133', email: 'defense@ironcladcyber.com', website: 'ironcladcyber.com', employee_count_range: '50-200' },
  { id: '39', business_name: 'Willow Creek Pet Care', registration_number: 'WC-2026-039', registration_date: '2026-05-30', status: 'active', entity_type: 'LLC', naics_code: '812910', industry: 'Other Services', city: 'Austin', state: 'TX', phone: '(512) 555-0134', employee_count_range: '1-10' },
  { id: '40', business_name: 'Meridian Architecture', registration_number: 'MA-2026-040', registration_date: '2026-04-01', status: 'active', entity_type: 'Partnership', naics_code: '541310', industry: 'Professional Services', city: 'Portland', state: 'OR', phone: '(503) 555-0135', email: 'studio@meridianarch.com', website: 'meridianarch.com', employee_count_range: '10-50' },
  { id: '41', business_name: 'Fusion Marketing Labs', registration_number: 'FM-2026-041', registration_date: '2026-06-08', status: 'active', entity_type: 'LLC', naics_code: '541810', industry: 'Arts', city: 'Chicago', state: 'IL', phone: '(312) 555-0136', employee_count_range: '10-50' },
  { id: '42', business_name: 'DeepDive Analytics Inc.', registration_number: 'DD-2026-042', registration_date: '2026-05-08', status: 'active', entity_type: 'Corporation', naics_code: '541614', industry: 'Technology', city: 'San Francisco', state: 'CA', phone: '(415) 555-0137', email: 'data@deepdive.ai', website: 'deepdive.ai', employee_count_range: '50-200' },
  { id: '43', business_name: 'Everest Home Builders', registration_number: 'EH-2026-043', registration_date: '2026-03-15', status: 'active', entity_type: 'LLC', naics_code: '236116', industry: 'Construction', city: 'Boise', state: 'ID', phone: '(208) 555-0138', employee_count_range: '50-200' },
  { id: '44', business_name: 'Liberty Tax Advisors', registration_number: 'LT-2026-044', registration_date: '2026-06-04', status: 'active', entity_type: 'Partnership', naics_code: '541213', industry: 'Finance', city: 'Phoenix', state: 'AZ', phone: '(602) 555-0139', employee_count_range: '1-10' },
  { id: '45', business_name: 'Zenith Aerospace', registration_number: 'ZA-2026-045', registration_date: '2026-02-20', status: 'active', entity_type: 'Corporation', naics_code: '336411', industry: 'Manufacturing', city: 'Wichita', state: 'KS', phone: '(316) 555-0140', website: 'zenithaero.com', employee_count_range: '500+' },
  { id: '46', business_name: 'Coastal Insurance Partners', registration_number: 'CI-2026-046', registration_date: '2026-05-25', status: 'active', entity_type: 'LLC', naics_code: '524210', industry: 'Finance', city: 'Tampa', state: 'FL', phone: '(813) 555-0141', email: 'quotes@coastalins.com', website: 'coastalins.com', employee_count_range: '10-50' },
  { id: '47', business_name: 'Timberline Outdoor Gear', registration_number: 'TO-2026-047', registration_date: '2026-06-06', status: 'active', entity_type: 'Corporation', naics_code: '451110', industry: 'Retail', city: 'Boulder', state: 'CO', phone: '(303) 555-0142', website: 'timberlinegear.com', employee_count_range: '50-200' },
  { id: '48', business_name: 'Patriot Logistics Group', registration_number: 'PG-2026-048', registration_date: '2026-04-10', status: 'active', entity_type: 'Corporation', naics_code: '484121', industry: 'Transportation', city: 'Columbus', state: 'OH', phone: '(614) 555-0143', employee_count_range: '200-500' },
  { id: '49', business_name: 'BrightStar Childcare', registration_number: 'BC-2026-049', registration_date: '2026-05-18', status: 'active', entity_type: 'LLC', naics_code: '624410', industry: 'Education', city: 'Raleigh', state: 'NC', phone: '(919) 555-0144', employee_count_range: '50-200' },
  { id: '50', business_name: 'Frontier Drilling Services', registration_number: 'FD-2026-050', registration_date: '2026-01-15', status: 'active', entity_type: 'Corporation', naics_code: '213111', industry: 'Mining', city: 'Oklahoma City', state: 'OK', phone: '(405) 555-0145', website: 'frontierdrilling.com', employee_count_range: '500+' },
];

export const mockApiKeys: ApiKey[] = [
  { id: '1', name: 'Production API Key', prefix: 'fl_prod****', created_at: '2026-05-01T10:00:00Z', last_used_at: '2026-06-08T14:30:00Z', is_active: true },
  { id: '2', name: 'Development Testing', prefix: 'fl_dev****', created_at: '2026-05-15T08:00:00Z', last_used_at: '2026-06-07T18:00:00Z', is_active: true },
  { id: '3', name: ' Zapier Integration', prefix: 'fl_zap****', created_at: '2026-04-20T12:00:00Z', last_used_at: '2026-06-01T09:00:00Z', is_active: true },
  { id: '4', name: 'Internal Analytics', prefix: 'fl_int****', created_at: '2026-03-10T15:00:00Z', is_active: false },
  { id: '5', name: 'Mobile App v2', prefix: 'fl_mob****', created_at: '2026-06-01T11:00:00Z', last_used_at: '2026-06-08T10:00:00Z', is_active: true },
];

export function generateDailyUsage(days: number = 30): UsageDay[] {
  const result: UsageDay[] = [];
  const base = 200;
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(); d.setDate(d.getDate() - i);
    const noise = Math.sin(i * 0.5) * 80 + Math.random() * 60 - 30;
    const weekend = d.getDay() === 0 || d.getDay() === 6 ? -40 : 0;
    result.push({
      date: d.toISOString().split('T')[0],
      calls: Math.max(50, Math.round(base + noise + weekend)),
    });
  }
  return result;
}

export const dailyUsage = generateDailyUsage(30);

export const monthlyUsage = [
  { month: 'Jan', calls: 4200 }, { month: 'Feb', calls: 3800 },
  { month: 'Mar', calls: 5100 }, { month: 'Apr', calls: 4700 },
  { month: 'May', calls: 6200 }, { month: 'Jun', calls: 5400 },
];

export const endpointBreakdown = [
  { name: 'GET /businesses', value: 2450 },
  { name: 'GET /businesses/search', value: 1820 },
  { name: 'GET /businesses/{id}', value: 890 },
  { name: 'GET /businesses/stats', value: 240 },
];

export const subscriptionPlans: SubscriptionPlan[] = [
  { id: 'free', name: 'Free', price: 0, monthly_api_limit: 100, rate_limit_per_minute: 10, features: ['100 API calls/month', '10 req/min rate limit', 'Basic filters', 'Email support'] },
  { id: 'starter', name: 'Starter', price: 49, monthly_api_limit: 1000, rate_limit_per_minute: 60, features: ['1,000 API calls/month', '60 req/min rate limit', 'Advanced filters', 'Full-text search', 'Priority email support'] },
  { id: 'pro', name: 'Pro', price: 199, monthly_api_limit: 5000, rate_limit_per_minute: 120, features: ['5,000 API calls/month', '120 req/min rate limit', 'All filters + search', 'Statistics endpoints', 'Priority support', 'Webhook notifications'] },
  { id: 'enterprise', name: 'Enterprise', price: 499, monthly_api_limit: 20000, rate_limit_per_minute: 300, features: ['20,000 API calls/month', '300 req/min rate limit', 'Everything in Pro', 'Custom data enrichment', 'Dedicated account manager', 'SLA guarantee'] },
];

export const currentPlan = subscriptionPlans[2]; // Pro

export const billingHistory = [
  { id: 'inv_1', date: '2026-06-01', amount: 199, status: 'Paid', description: 'Pro Plan — June 2026' },
  { id: 'inv_2', date: '2026-05-01', amount: 199, status: 'Paid', description: 'Pro Plan — May 2026' },
  { id: 'inv_3', date: '2026-04-01', amount: 49, status: 'Paid', description: 'Starter Plan — April 2026' },
];

export const recentActivity = [
  { id: '1', endpoint: 'GET /api/v1/businesses', status: 200, timestamp: '2026-06-08T14:30:00Z', ip: '192.168.1.45' },
  { id: '2', endpoint: 'GET /api/v1/businesses/search', status: 200, timestamp: '2026-06-08T14:28:00Z', ip: '192.168.1.45' },
  { id: '3', endpoint: 'GET /api/v1/businesses/123', status: 200, timestamp: '2026-06-08T14:25:00Z', ip: '192.168.1.45' },
  { id: '4', endpoint: 'GET /api/v1/businesses/stats', status: 200, timestamp: '2026-06-08T14:20:00Z', ip: '192.168.1.45' },
  { id: '5', endpoint: 'GET /api/v1/businesses', status: 429, timestamp: '2026-06-08T14:15:00Z', ip: '203.0.113.12' },
  { id: '6', endpoint: 'GET /api/v1/businesses/search', status: 200, timestamp: '2026-06-08T14:10:00Z', ip: '192.168.1.45' },
  { id: '7', endpoint: 'GET /api/v1/businesses', status: 200, timestamp: '2026-06-08T14:05:00Z', ip: '192.168.1.45' },
  { id: '8', endpoint: 'GET /api/v1/businesses/search', status: 200, timestamp: '2026-06-08T14:00:00Z', ip: '192.168.1.45' },
  { id: '9', endpoint: 'GET /api/v1/businesses', status: 200, timestamp: '2026-06-08T13:55:00Z', ip: '198.51.100.8' },
  { id: '10', endpoint: 'GET /api/v1/businesses/456', status: 404, timestamp: '2026-06-08T13:50:00Z', ip: '192.168.1.45' },
];

export const mockUser = {
  email: 'john@example.com',
  first_name: 'John',
  last_name: 'Demo',
  plan: 'Pro',
};
