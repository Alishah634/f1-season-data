#!/usr/bin/env python3
            # First row is P1

import argparse

import fastf1
from fastf1.ergast import Ergast

import logging
import pandas as pd
import sys 

def setup_logging(SUPPRESS_API):
    # If I want to see the API meesages:
    if not SUPPRESS_API:
        return

    # 1. Mute the noise
    logging.getLogger('fastf1').setLevel(logging.CRITICAL)
    # Mute the 'req' or 'core' logs, silence them specifically:
    logging.getLogger('fastf1.core').setLevel(logging.CRITICAL)
    logging.getLogger('fastf1.req').setLevel(logging.CRITICAL)

# Optional: Set a cache directory globally so I don't forget
fastf1.Cache.enable_cache('/home/syedali/.cache/fastf1/')

def get_season_tire_stress(year: int):
    """
    Finds the driver who did the most laps on a single set of tires 
    (proxy for highest tire stress/potential pressure drop-off).
    """
    schedule = fastf1.get_event_schedule(year)
    race_events = schedule[schedule['EventFormat'].isin(['conventional', 'sprint'])]
    
    stress_data = []

    print(f"--- Analyzing Tire Usage for {year} (This may take a moment) ---")
    
    for _, event in race_events.iterrows():
        try:
            session = fastf1.get_session(year, event['RoundNumber'], 'R')
            session.load(telemetry=False, weather=False)
            laps = session.laps
            
            # Group by driver and stint to find the longest stint
            stints = laps.groupby(['Driver', 'Stint', 'Compound']).size().reset_index(name='LapCount')
            max_stint = stints.loc[stints['LapCount'].idxmax()]
            
            stress_data.append({
                'GP': event['EventName'],
                'Driver': max_stint['Driver'],
                'Laps': max_stint['LapCount'],
                'Compound': max_stint['Compound']
            })
        except Exception:
            continue

    df = pd.DataFrame(stress_data)
    if not df.empty:
        extreme = df.loc[df['Laps'].idxmax()]
        print(f"\nMAXIMUM TIRE STRESS FOUND:")
        print(f"Race: {extreme['GP']}")
        print(f"Driver: {extreme['Driver']}")
        print(f"Stint Length: {extreme['Laps']} laps on {extreme['Compound']} tires.")
    else:
        print("No tire data found for this season.")

def is_valid_race(year: int, race_input: str) -> tuple[bool, str]:
    """
    Checks if a race input is valid for a given year.
    Returns (True, official_name) or (False, "").
    """
    try:
        schedule = fastf1.get_event_schedule(year)
        # Normalize input
        search_term = str(race_input).strip().lower()

        # We check against RoundNumber, EventName, and Location
        for _, row in schedule.iterrows():
            if (search_term == str(row['RoundNumber'])) or \
               (search_term in row['EventName'].lower()) or \
               (search_term in row['Location'].lower()):
                return True, row['EventName']
        
        return False, ""
    except Exception:
        return False, ""

def get_driver_season_results(year: int, identifier: str):
    """Fetches results using either Driver Abbreviation (LEC) or DriverID (leclerc)."""
    schedule = fastf1.get_event_schedule(year)
    race_events = schedule[schedule['EventFormat'].isin(['conventional', 'sprint'])]
    
    # Normalize input
    search_term = identifier.strip().lower()
    
    print(f"--- Fetching {year} results for: {identifier.upper()} ---")
    results_list = []

    for index, event in race_events.iterrows():
        round_num = event['RoundNumber']
        gp_name = event['EventName']
        try:
            session = fastf1.get_session(year, round_num, 'R')
            session.load(telemetry=False, weather=False, laps=False)
            
            # Search in both Abbreviation and DriverId
            # We lowercase everything for a case-insensitive match
            res = session.results
            driver_res = res[
                (res['Abbreviation'].str.lower() == search_term) | 
                (res['DriverId'].str.lower() == search_term)
            ]
            
            if not driver_res.empty:
                row = driver_res.iloc[0]
                # Convert position to int for clean printing, handle potential non-integers
                pos = int(row['Position']) if pd.notnull(row['Position']) else "NC"
                results_list.append((round_num, gp_name, pos, row['Status']))
            else:
                results_list.append((round_num, gp_name, "N/A", "Not in results"))
        except Exception as e:
            results_list.append((round_num, gp_name, "ERR", "Session load failed"))

    # Display results
    print(f"{'Rd':<4} | {'Grand Prix':<30} | {'Pos':<5} | {'Status'}")
    print("-" * 65)
    for rd, gp, pos, status in results_list:
        print(f"{rd:<4} | {gp:<30} | {pos:<5} | {status}")

def get_all_driver_info(year: int) -> pd.DataFrame:
    # Returns pandas dataframe of all drivers from a specified year:
    ergast = Ergast()
    return ergast.get_driver_info(season=year)

def get_race_list(year: int):
    # Fetch the full season schedule:
    schedule = fastf1.get_event_schedule(year)

    # and select the most useful columns for a CLI
    races = schedule[schedule['EventFormat'] != 'testing']

    return races[['RoundNumber', 'EventName', 'Location', 'EventDate']]

def get_session_results(year: int, race: str, type='R'):
    valid, official_name = is_valid_race(year, race)
    if not valid:
        return f"Error: '{race}' is not a recognized race for {year}. Check the schedule with -s."

    try:
        session = fastf1.get_session(year, official_name, type)
        session.load(telemetry=True, weather=False, laps=False)
        return session.results[['Abbreviation', 'FullName', 'TeamName', 'Position', 'Status']]
    except Exception as e:
        return f"Error loading session: {e}"

def get_season_world_champion(year: int) -> pd.core.series.Series:
    # Ergast returns a list of standings; the first index [0] is the champion
    ergast = Ergast()
    winner_data = ergast.get_driver_standings(season=year)
    champion = winner_data.content[0].iloc[0]
    return champion 

def display_season_world_champion(year: int) -> None:
    champion = get_season_world_champion(year)
    print()
    print(f"--- {year} World Drivers' Champion ---")
    print(f"Driver: {champion['givenName']} {champion['familyName']} ({champion['driverId']})")
    print(f"Points: {champion['points']} | Wins: {champion['wins']}")

def process_entire_season(year: int):
    # 1. Get the schedule
    schedule = fastf1.get_event_schedule(year)

    # 2. Filter out non-race events (like 'Pre-season Test')
    # Use 'conventional' and 'sprint' to get actual Grand Prix weekends
    race_events = schedule[schedule['EventFormat'].isin(['conventional', 'sprint'])]

    print(f"--- Processing {len(race_events)} races for {year} ---")

    winners = list()
    for index, event in race_events.iterrows():
        round_num = event['RoundNumber']
        gp_name = event['EventName']

        try:
            # 3. Load the Race ('R') session for this round
            session = fastf1.get_session(year, round_num, 'R')

            # Use telemetry=False to keep your machine "lean"
            session.load(telemetry=False, weather=False)

            # 4. DO SOMETHING (like getting the winner for the race)
            # First row is P1
            winner = session.results.iloc[0] 

            winners.append((round_num, gp_name, winner['FullName'], winner['TeamName']))

        except Exception as e:
            print(f"Could not load Round {round_num} ({gp_name}): {e}")

    for results in winners:
        round_num, gp_name, name, team = results

        # Reserve 30 characters for the GP name, left-aligned
        print(f"Round {round_num}: {gp_name:<30} | Winner: {name} ({team})")


def run_cli(args_list=None):
    parser = argparse.ArgumentParser(description="FastF1 CLI Data Fetcher")

    # Arguments
    parser.add_argument("-y", "--year", type=int, required=True, default=2023, help="Year of the season")
    parser.add_argument("-s", "--sched", action='store_true', help="Display the schedule for the specified season")
    parser.add_argument("-d", "--driver", type=str, help="Get season results for a specific driver (use abbreviation, e.g., 'VER')")
    parser.add_argument("--gd", "--get-data")
    parser.add_argument("-l", "--list-drivers", action="store_true", help="List all drivers for the year")
    parser.add_argument("-r", "--race", type=str, help="Specify a race (e.g., 'Spa', 'Monaco')")
    parser.add_argument("-t", "--type", type=str, default='R', help="Session type: R, Q, FP1, FP2, FP3")
    parser.add_argument("-ra", "--race-all", action="store_true", help="For all races (e.g., 'Spa', 'Monaco')")
    parser.add_argument("-sai", "--show-api-info", action="store_false", help="Default disables API info prints, specify this flag to observe the API calls")

    parser.add_argument("-ts", "--tire-stress", action="store_true", help="Find the longest tire stint of the season")


    parser.print_help()

    args = parser.parse_args(args_list)

    # Do I need to supress-api-info?
    setup_logging(args.show_api_info)

    year = args.year

    # Add to run_cli() logic:
    if args.tire_stress:
        get_season_tire_stress(args.year)

    # Print all the drivers for a specified season:
    if args.list_drivers:
        print("--- Drivers for the season ---")
        drivers = get_all_driver_info(year)

        # Check which columns actually exist to avoid the KeyError
        available_cols = drivers.columns.tolist()

        # We'll target these, but only if they actually exist in the dataframe
        target_cols = ['driverId', 'givenName', 'familyName', 'nationality']
        existing_cols = [c for c in target_cols if c in available_cols]

        if not existing_cols:
            # Fallback: if our targets aren't there, just show what we have
            print(drivers.head())
        else:
            print(drivers[existing_cols].to_string(index=False))
        # Showing just the key columns for a cleaner CLI output
        #print(drivers[['driverId', 'givenName', 'familyName', 'nationality']])

    # If the user specifically wants a driver's season history
    if args.driver:
        get_driver_season_results(year, args.driver)
        display_season_world_champion(year)

    """Print the scehdule for that season:"""
    if args.sched:
        races_df = get_race_list(year)
        print(f"--- F1 {year} Schedule ---")
        print(races_df.to_string(index=False))

    valid, race = is_valid_race(year, args.race)

    if args.race:
        if not valid:
            print(f"{args.race} is total nonsense for the {year} season. Use -s to see valid races.")
            sys.exit(0)

        print(f"--- Results for {args.year} {race} ({args.type}) ---")
        results = get_session_results(args.year, race, args.type)
        print(results)
        display_season_world_champion(year)

    if args.race_all:
        process_entire_season(year)
        display_season_world_champion(year)


if __name__ == "__main__":
    run_cli()
