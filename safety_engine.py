import pandas as pd
import re
import os


class DrugSafetyEngine:
    def __init__(self, cdac_folder, who_csv_path):
        print("⏳ Initializing DrugSafe Pro Safety Engine...")
        
        # Load Indian Brands
        brand_file = os.path.join(cdac_folder, "BrandMaster.txt")
        self.brands_df = pd.read_csv(
            brand_file, sep='\t', quoting=3, 
            on_bad_lines='skip', index_col=False, low_memory=False
        )
        
        # Load WHO Limits
        self.who_df = pd.read_csv(who_csv_path)
        
        self.who_drug_col = 'atc_name'
        self.who_limit_col = 'ddd'
        self.who_uom_col = 'uom'

        self.who_df[self.who_drug_col] = self.who_df[self.who_drug_col].astype(str)
        self.who_df[self.who_limit_col] = self.who_df[self.who_limit_col].astype(str)
        self.who_df[self.who_uom_col] = self.who_df[self.who_uom_col].astype(str)
        
        print("✅ WHO/C-DAC Safety Engine Online.")

    @staticmethod
    def _normalize_name(name):
        text = str(name or '').lower().strip()
        text = re.sub(r'\(.*?\)', ' ', text)
        text = re.sub(r'[^a-z0-9\s\-]', ' ', text)
        return re.sub(r'\s+', ' ', text).strip()

    @staticmethod
    def _ddd_to_mg(value, unit):
        try:
            ddd = float(value)
        except Exception:
            return None

        unit = str(unit or '').strip().lower()
        if unit == 'g':
            return ddd * 1000.0
        if unit == 'mcg':
            return ddd * 0.001
        return ddd

    def get_limit_for_generic(self, generic_name):
        normalized = self._normalize_name(generic_name)
        if not normalized:
            return {"status": "error", "message": "Empty drug name."}

        who_names = self.who_df[self.who_drug_col].fillna('').astype(str).map(self._normalize_name)

        exact = self.who_df[who_names == normalized]
        row = None
        if not exact.empty:
            row = exact.iloc[0]
        else:
            contains = self.who_df[who_names.str.contains(re.escape(normalized), na=False)]
            if contains.empty:
                contains = self.who_df[who_names.apply(lambda n: normalized in n.split() if n else False)]
            if not contains.empty:
                row = contains.iloc[0]

        if row is None:
            return {
                "status": "warning",
                "message": f"No WHO DDD match found for '{generic_name}'."
            }

        limit_mg = self._ddd_to_mg(row[self.who_limit_col], row[self.who_uom_col])
        if limit_mg is None:
            return {
                "status": "warning",
                "message": f"WHO DDD unavailable for '{generic_name}'."
            }

        return {
            "status": "success",
            "generic_salt": self._normalize_name(row[self.who_drug_col]),
            "daily_limit": float(limit_mg),
            "atc_code": row.get('atc_code', None)
        }

    def get_dosage_limit(self, brand_name):
        """Takes an Indian brand name and returns the generic limit strictly from the WHO dataset."""
        try:
            # 1. Search the Indian Database for the Brand
            match = self.brands_df[self.brands_df['Brand Name'].str.contains(brand_name, case=False, na=False)]
            
            if match.empty:
                return {"status": "error", "message": f"Brand '{brand_name}' not found."}
            
            full_cdac_name = match.iloc[0]['Brand Name']
            
            # 2. Extract Generic Salt via Regex
            extracted = re.search(r'\((.*?)\)', full_cdac_name)
            if not extracted:
                return {"status": "error", "message": f"Could not parse ingredients from: {full_cdac_name}"}
                
            generic_salt = extracted.group(1).strip().lower()
            
            limit_data = self.get_limit_for_generic(generic_salt)
            if limit_data.get("status") != "success":
                return {
                    "status": "warning",
                    "message": f"Generic '{generic_salt}' identified, but WHO DDD is unavailable."
                }

            return {
                "status": "success",
                "brand_input": brand_name,
                "generic_salt": limit_data["generic_salt"],
                "daily_limit": limit_data["daily_limit"],
                "atc_code": limit_data.get("atc_code")
            }
        except Exception as e:
            return {"status": "error", "message": str(e)}