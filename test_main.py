import pytest
from unittest.mock import patch, MagicMock
import pandas as pd
import subprocess
from main import is_valid_race, setup_logging

# 1. Test the logic of is_valid_race
def test_is_valid_race_success():
    # We mock the schedule so we don't hit the API
    mock_schedule = pd.DataFrame({
        'RoundNumber': [1],
        'EventName': ['Australian Grand Prix'],
        'Location': ['Melbourne']
    })
    
    with patch('fastf1.get_event_schedule', return_value=mock_schedule):
        valid, name = is_valid_race(2023, "Australia")
        assert valid is True
        assert name == "Australian Grand Prix"

def test_is_valid_race_invalid():
    mock_schedule = pd.DataFrame({
        'RoundNumber': [1],
        'EventName': ['Australian Grand Prix'],
        'Location': ['Melbourne']
    })
    
    with patch('fastf1.get_event_schedule', return_value=mock_schedule):
        valid, name = is_valid_race(2023, "NonsenseRace")
        assert valid is False
        assert name == ""

# 2. Test the logging setup
def test_setup_logging_mutes_when_true():
    with patch('logging.getLogger') as mock_get_logger:
        # According to your code: if True, it mutes (calls getLogger)
        setup_logging(True) 
        assert mock_get_logger.call_count == 3

def test_setup_logging_does_nothing_when_false():
    with patch('logging.getLogger') as mock_get_logger:
        # According to your code: if not SUPPRESS_API, it returns immediately
        setup_logging(False)
        mock_get_logger.assert_not_called()

def test_get_all_driver_info():
    # Create a fake dataframe that looks like what Ergast returns
    mock_df = pd.DataFrame({
        'driverId': ['leclerc'],
        'givenName': ['Charles'],
        'familyName': ['Leclerc'],
        'nationality': ['Monegasque']
    })

    # Patch the Ergast class method
    with patch('fastf1.ergast.Ergast.get_driver_info', return_value=mock_df):
        from main import get_all_driver_info
        result = get_all_driver_info(2018)
        
        assert len(result) == 1
        assert result.iloc[0]['driverId'] == 'leclerc'

@patch('fastf1.get_session')
@patch('fastf1.get_event_schedule')
def test_get_driver_season_results(mock_sched, mock_session):
    # Mock Schedule (1 race)
    mock_sched.return_value = pd.DataFrame({
        'RoundNumber': [1],
        'EventName': ['Melbourne'],
        'EventFormat': ['conventional']
    })
    
    # Mock Session and Results
    mock_sess_obj = MagicMock()
    mock_sess_obj.results = pd.DataFrame({
        'Abbreviation': ['LEC'],
        'DriverId': ['leclerc'],
        'Position': [1.0],
        'Status': ['Finished']
    })
    mock_session.return_value = mock_sess_obj
    
    from main import get_driver_season_results
    # This will now run the loop and the try block without hitting the internet
    get_driver_season_results(2018, "LEC") 
    
    mock_session.assert_called_once()


@patch('fastf1.get_session')
@patch('fastf1.get_event_schedule')
def test_get_driver_season_results_error_path(mock_sched, mock_session):
    mock_sched.return_value = pd.DataFrame({
        'RoundNumber': [1],
        'EventName': ['Melbourne'],
        'EventFormat': ['conventional']
    })
    
    # Force an exception when load() is called
    mock_sess_obj = MagicMock()
    mock_sess_obj.load.side_effect = Exception("API Down")
    mock_session.return_value = mock_sess_obj
    
    from main import get_driver_season_results
    get_driver_season_results(2018, "LEC")
    # This covers the 'except' block in your code!


def test_cli_execution_smoke():
    # Runs the actual script as a shell command
    # -y 2018 is required, so we provide it
    result = subprocess.run(
        ['python3', 'main.py', '-y', '2018', '-h'], 
        capture_output=True, text=True
    )
    assert result.returncode == 0
    assert "usage: main.py" in result.stdout

def test_get_season_world_champion():
    # Mocking the complex nested structure of Ergast QueryResult
    mock_champion = pd.Series({
        'givenName': 'Lewis',
        'familyName': 'Hamilton',
        'driverId': 'hamilton',
        'points': '384',
        'wins': '11'
    })
    
    # Ergast returns a QueryResult where .content[0] is a DataFrame
    mock_result = MagicMock()
    mock_result.content = [pd.DataFrame([mock_champion])]

    with patch('fastf1.ergast.Ergast.get_driver_standings', return_value=mock_result):
        from main import get_season_world_champion
        res = get_season_world_champion(2014)
        assert res['familyName'] == 'Hamilton'

@patch('fastf1.get_session')
@patch('fastf1.get_event_schedule')
def test_process_entire_season(mock_sched, mock_session):
    # Mock 2 races
    mock_sched.return_value = pd.DataFrame({
        'RoundNumber': [1, 2],
        'EventName': ['Race 1', 'Race 2'],
        'EventFormat': ['conventional', 'conventional']
    })
    
    # Mock session results
    mock_sess_obj = MagicMock()
    mock_sess_obj.results = pd.DataFrame([{
        'FullName': 'Max Verstappen',
        'TeamName': 'Red Bull'
    }])
    mock_session.return_value = mock_sess_obj
    
    from main import process_entire_season
    process_entire_season(2023)
    
    # Ensure it tried to load both races
    assert mock_session.call_count == 2

def test_is_valid_race_exception():
    with patch('fastf1.get_event_schedule', side_effect=Exception("Connection Error")):
        valid, name = is_valid_race(2023, "Australia")
        assert valid is False
        assert name == ""

@patch('fastf1.get_event_schedule')
def test_get_race_list(mock_sched):
    mock_sched.return_value = pd.DataFrame({
        'RoundNumber': [1],
        'EventName': ['Grand Prix'],
        'Location': ['Place'],
        'EventDate': ['2023-01-01'],
        'EventFormat': ['conventional']
    })
    from main import get_race_list
    res = get_race_list(2023)
    assert not res.empty
    assert 'EventName' in res.columns

@patch('main.is_valid_race')
def test_get_session_results_invalid_race(mock_val):
    mock_val.return_value = (False, "")
    from main import get_session_results
    res = get_session_results(2023, "FakeRace")
    assert "is not a recognized race" in res

@patch('fastf1.get_session')
@patch('main.is_valid_race')
def test_get_session_results_load_fail(mock_val, mock_sess):
    mock_val.return_value = (True, "Real Race")
    mock_sess.side_effect = Exception("Load Failed")
    from main import get_session_results
    res = get_session_results(2023, "Real Race")
    assert "Error loading session" in res

@patch('main.get_season_world_champion')
def test_display_season_world_champion(mock_get):
    mock_get.return_value = {'givenName': 'Lewis', 'familyName': 'Hamilton', 
                             'driverId': 'ham', 'points': '100', 'wins': '5'}
    from main import display_season_world_champion
    # This just ensures it runs without error
    display_season_world_champion(2023)

@patch('fastf1.get_session')
@patch('main.is_valid_race')
def test_get_session_results_exception(mock_is_valid, mock_get_session):
    # Mock valid race but session.load() fails
    mock_is_valid.return_value = (True, "Monaco Grand Prix")
    mock_session = MagicMock()
    mock_session.load.side_effect = Exception("FastF1 Error")
    mock_get_session.return_value = mock_session
    
    from main import get_session_results
    result = get_session_results(2023, "Monaco")
    assert "Error loading session" in result

@patch('main.get_all_driver_info')
def test_full_cli_list_drivers(mock_info):
    # 1. Setup mock data so we don't hit the API
    mock_info.return_value = pd.DataFrame({'driverId': ['ver'], 'givenName': ['Max']})
    
    from main import run_cli
    
    # 2. Call the function with specific 'fake' arguments
    # This triggers the 'if args.list_drivers' block inside the function!
    run_cli(['--year', '2023', '--list-drivers'])
    
    # 3. Verify it worked
    mock_info.assert_called_once_with(2023)

@patch('main.get_session_results')
@patch('main.is_valid_race')
def test_cli_race_results(mock_is_valid, mock_get_results):
    # Setup mocks
    mock_is_valid.return_value = (True, "Monaco Grand Prix")
    mock_get_results.return_value = pd.DataFrame({'Pos': [1], 'Driver': ['VER']})
    
    from main import run_cli
    # This 'drives' the coverage tool through the --race logic block
    run_cli(['-y', '2023', '-r', 'Monaco'])
    
    mock_get_results.assert_called_once()

def test_cli_remaining_flags(capsys):
    with patch('main.get_driver_season_results') as m1, \
         patch('main.get_race_list') as m2, \
         patch('main.process_entire_season') as m3, \
         patch('main.is_valid_race') as m4, \
         patch('main.display_season_world_champion') as m5: # Mocking this stops extra print noise
        
        # Default mock return value so the 'unpacking' (valid, race) doesn't fail
        m4.return_value = (True, "Monaco Grand Prix")
        
        from main import run_cli
        
        # 1. Test Driver Flag (Hits 213-214)
        run_cli(['-y', '2023', '-d', 'VER'])
        m1.assert_called()

        # 2. Test Schedule Flag (Hits 218-220)
        m2.return_value = pd.DataFrame({'Rd': [1], 'Event': ['Test']})
        run_cli(['-y', '2023', '-s'])
        m2.assert_called()

        # 3. Test Race All Flag (Hits 235-236)
        run_cli(['-y', '2023', '-ra'])
        m3.assert_called()

        # 4. Test Invalid Race path (Hits 226-227)
        m4.return_value = (False, "")
        # We wrap in try/except because your script likely sys.exits on invalid races
        try:
            run_cli(['-y', '2023', '-r', 'FakeRace'])
        except SystemExit:
            pass

@patch('fastf1.get_session')
def test_process_entire_season_exception(mock_get_session, capsys):
    # Setup: mock a schedule but make the session loader fail
    mock_session = MagicMock()
    mock_session.load.side_effect = Exception("API Timeout")
    mock_get_session.return_value = mock_session
    
    # We need a mock schedule to loop through
    with patch('fastf1.get_event_schedule') as mock_sched:
        mock_sched.return_value = pd.DataFrame({
            'RoundNumber': [1], 'EventName': ['Test GP'], 'EventFormat': ['conventional']
        })
        from main import process_entire_season
        process_entire_season(2023)
        
    # Check that it hit the 'except' block and printed the error
    captured = capsys.readouterr()
    assert "Could not load Round 1" in captured.out

@patch('fastf1.get_event_schedule')
def test_get_race_list_with_testing(mock_sched):
    # Create a schedule that includes a testing event
    mock_sched.return_value = pd.DataFrame({
        'RoundNumber': [0, 1],
        'EventName': ['Pre-season Test', 'Bahrain GP'],
        'Location': ['Sakhir', 'Sakhir'],
        'EventDate': ['2023-02-23', '2023-03-05'],
        'EventFormat': ['testing', 'conventional']
    })
    from main import get_race_list
    res = get_race_list(2023)
    # This proves line 80 works by filtering out the 'testing' row
    assert len(res) == 1
    assert res.iloc[0]['EventName'] == 'Bahrain GP'

@patch('main.get_all_driver_info')
def test_run_cli_list_drivers_no_target_cols(mock_info, capsys):
    # Create a DataFrame with completely different columns
    mock_info.return_value = pd.DataFrame({
        'random_col': ['data1'],
        'other_col': ['data2']
    })
    
    from main import run_cli
    # This triggers line 205 because 'existing_cols' will be empty
    run_cli(['-y', '2023', '-l'])
    
    captured = capsys.readouterr()
    # Verify that it fell back to printing the head() of the dataframe
    assert "random_col" in captured.out

@patch('fastf1.get_session')
@patch('main.is_valid_race')
def test_get_session_results_success(mock_is_valid, mock_get_session):
    # 1. Setup mocks
    mock_is_valid.return_value = (True, "British Grand Prix")
    
    mock_results = pd.DataFrame({
        'Abbreviation': ['HAM'],
        'FullName': ['Lewis Hamilton'],
        'TeamName': ['Mercedes'],
        'Position': [1.0],
        'Status': ['Finished']
    })
    
    mock_session = MagicMock()
    mock_session.results = mock_results
    mock_get_session.return_value = mock_session
    
    from main import get_session_results
    # 2. Call the real function
    result = get_session_results(2023, "Silverstone")
    
    # 3. Assertions
    assert isinstance(result, pd.DataFrame)
    assert result.iloc[0]['Abbreviation'] == 'HAM'


@patch('fastf1.get_session')
@patch('fastf1.get_event_schedule')
def test_get_driver_season_results_driver_missing(mock_sched, mock_session):
    # 1. Mock a schedule with 1 race
    mock_sched.return_value = pd.DataFrame({
        'RoundNumber': [1],
        'EventName': ['Monaco GP'],
        'EventFormat': ['conventional']
    })
    
    # 2. Mock a session where the results DO NOT contain our driver ('ALO')
    mock_sess_obj = MagicMock()
    mock_sess_obj.results = pd.DataFrame({
        'Abbreviation': ['VER', 'HAM'], # ALO is missing!
        'Position': [1.0, 2.0]
    })
    mock_session.return_value = mock_sess_obj
    
    from main import get_driver_season_results
    # 3. Call the function for 'ALO'
    get_driver_season_results(2023, "ALO")
    
    # This hits line 80 because 'ALO' isn't in mock_sess_obj.results
    mock_session.assert_called_once()
