import requests
import json

def run_manual_api_check():
    base_url = "http://localhost:8000/api"

    # 1. Test Login with seeded email
    res = requests.post(f"{base_url}/auth/login", json={"email": "dr.chen@cambridge.edu", "password": "academic123"})
    print("1. Lecturer Login:", res.status_code, res.json().get("user", {}).get("email"))
    token = res.json()["access_token"]

    # 2. Test Login with a NEW unseeded email (requirement 2)
    new_user_res = requests.post(f"{base_url}/auth/login", json={"email": "prof.smith@oxford.ac.uk", "password": "securePass123", "role": "lecturer"})
    print("2. New Email Auto-Provision Login:", new_user_res.status_code, new_user_res.json().get("user", {}).get("email"))

    # 3. Fetch reviews as authenticated user
    headers = {"Authorization": f"Bearer {token}"}
    reviews_res = requests.get(f"{base_url}/reviews", headers=headers)
    print("3. Fetch Reviews:", reviews_res.status_code)
    reviews = reviews_res.json()
    print(f"Total reviews in system: {len(reviews)}")
    for r in reviews:
        print(f"  - Review #{r['id']}: '{r['title']}' by {r['student_name']} (Status: {r['status']}, Score: {r.get('overall_score')}%, Findings: {r.get('findings_count')})")

if __name__ == "__main__":
    run_manual_api_check()
