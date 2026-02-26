"""
Sector Mapping Configuration
Maps 126 NSE sectors to 10 core sectors
"""

SECTOR_MAPPING = {
    # Technology
    'Computers - Software & Consulting': 'Technology',
    'Software Products': 'Technology',
    'IT Enabled Services': 'Technology',
    'Business Process Outsourcing (BPO)/ Knowledge Process Outsourcing (KPO)': 'Technology',
    'Internet & Catalogue Retail': 'Technology',
    'E-Retail/ E-Commerce': 'Technology',
    'Financial Technology (Fintech)': 'Technology',
    
    # Financial Services
    'Private Sector Bank': 'Financial Services',
    'Public Sector Bank': 'Financial Services',
    'Other Bank': 'Financial Services',
    'Non Banking Financial Company (NBFC)': 'Financial Services',
    'Housing Finance Company': 'Financial Services',
    'Microfinance Institutions': 'Financial Services',
    'Financial Institution': 'Financial Services',
    'Asset Management Company': 'Financial Services',
    'Stockbroking & Allied': 'Financial Services',
    'Financial Products Distributor': 'Financial Services',
    'Other Financial Services': 'Financial Services',
    'Investment Company': 'Financial Services',
    'Holding Company': 'Financial Services',
    'Life Insurance': 'Financial Services',
    'General Insurance': 'Financial Services',
    'Exchange and Data Platform': 'Financial Services',
    'Depositories Clearing Houses and Other Intermediaries': 'Financial Services',
    
    # Healthcare
    'Pharmaceuticals': 'Healthcare',
    'Hospital': 'Healthcare',
    'Healthcare Service Provider': 'Healthcare',
    'Healthcare Research Analytics & Technology': 'Healthcare',
    'Medical Equipment & Supplies': 'Healthcare',
    
    # Auto
    'Passenger Cars & Utility Vehicles': 'Auto',
    '2/3 Wheelers': 'Auto',
    'Commercial Vehicles': 'Auto',
    'Tractors': 'Auto',
    'Construction Vehicles': 'Auto',
    'Auto Components & Equipments': 'Auto',
    'Tyres & Rubber Products': 'Auto',
    
    # Energy
    'Oil Exploration & Production': 'Energy',
    'Refineries & Marketing': 'Energy',
    'LPG/CNG/PNG/LNG Supplier': 'Energy',
    'Gas Transmission/Marketing': 'Energy',
    'Oil Storage & Transportation': 'Energy',
    'Power Generation': 'Energy',
    'Integrated Power Utilities': 'Energy',
    'Power - Transmission': 'Energy',
    'Power Distribution': 'Energy',
    'Coal': 'Energy',
    
    # Metals & Materials
    'Iron & Steel': 'Metals & Materials',
    'Iron & Steel Products': 'Metals & Materials',
    'Aluminium': 'Metals & Materials',
    'Copper': 'Metals & Materials',
    'Zinc': 'Metals & Materials',
    'Diversified Metals': 'Metals & Materials',
    'Industrial Minerals': 'Metals & Materials',
    'Cement & Cement Products': 'Metals & Materials',
    'Ceramics': 'Metals & Materials',
    'Sanitary Ware': 'Metals & Materials',
    'Plywood Boards/ Laminates': 'Metals & Materials',
    'Plastic Products - Industrial': 'Metals & Materials',
    'Electrodes & Refractories': 'Metals & Materials',
    'Carbon Black': 'Metals & Materials',
    
    # Infrastructure
    'Civil Construction': 'Infrastructure',
    'Residential Commercial Projects': 'Infrastructure',
    'Port & Port services': 'Infrastructure',
    'Airport & Airport services': 'Infrastructure',
    'Shipping': 'Infrastructure',
    'Ship Building & Allied Services': 'Infrastructure',
    'Railway Wagons': 'Infrastructure',
    'Logistics Solution Provider': 'Infrastructure',
    'Airline': 'Infrastructure',
    
    # Chemicals
    'Specialty Chemicals': 'Chemicals',
    'Commodity Chemicals': 'Chemicals',
    'Pesticides & Agrochemicals': 'Chemicals',
    'Fertilizers': 'Chemicals',
    'Petrochemicals': 'Chemicals',
    'Paints': 'Chemicals',
    'Explosives': 'Chemicals',
    
    # Consumer
    'Diversified FMCG': 'Consumer',
    'Personal Care': 'Consumer',
    'Household Products': 'Consumer',
    'Packaged Foods': 'Consumer',
    'Other Food Products': 'Consumer',
    'Edible Oil': 'Consumer',
    'Tea & Coffee': 'Consumer',
    'Other Beverages': 'Consumer',
    'Breweries & Distilleries': 'Consumer',
    'Cigarettes & Tobacco Products': 'Consumer',
    'Footwear': 'Consumer',
    'Garments & Apparels': 'Consumer',
    'Gems Jewellery And Watches': 'Consumer',
    'Household Appliances': 'Consumer',
    'Consumer Electronics': 'Consumer',
    'Diversified Retail': 'Consumer',
    'Speciality Retail': 'Consumer',
    'Hotels & Resorts': 'Consumer',
    'Restaurants': 'Consumer',
    'Tour Travel Related Services': 'Consumer',
    'TV Broadcasting & Software Production': 'Consumer',
    'Film Production Distribution & Exhibition': 'Consumer',
    'Media & Entertainment': 'Consumer',
    
    # Industrials
    'Heavy Electrical Equipment': 'Industrials',
    'Other Electrical Equipment': 'Industrials',
    'Cables - Electricals': 'Industrials',
    'Compressors Pumps & Diesel Engines': 'Industrials',
    'Industrial Products': 'Industrials',
    'Other Industrial Products': 'Industrials',
    'Industrial Gases': 'Industrials',
    'Abrasives & Bearings': 'Industrials',
    'Castings & Forgings': 'Industrials',
    'Aerospace & Defense': 'Industrials',
    'Other Textile Products': 'Industrials',
    'Paper & Paper Products': 'Industrials',
    'Other Agricultural Products': 'Industrials',
    'Animal Feed': 'Industrials',
    'Sugar': 'Industrials',
    'Stationary': 'Industrials',
    'Lubricants': 'Industrials',
    'Diversified Commercial Services': 'Industrials',
    'Trading & Distributors': 'Industrials',
    'Trading - Minerals': 'Industrials',
    'Trading - Gas': 'Industrials',
    'Diversified': 'Industrials',
    
    # Telecom
    'Telecom - Cellular & Fixed line services': 'Telecom',
    'Telecom - Equipment & Accessories': 'Telecom',
    'Telecom - Infrastructure': 'Telecom',
    'Other Telecom Services': 'Telecom',
}

def get_core_sector(nse_sector):
    """Map NSE sector to core sector"""
    return SECTOR_MAPPING.get(nse_sector, 'Unknown')

def get_all_core_sectors():
    """Get list of unique core sectors"""
    return sorted(set(SECTOR_MAPPING.values()))
